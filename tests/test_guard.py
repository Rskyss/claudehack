"""Fault injection on an ephemeral local proxy and loopback echo service only."""

import asyncio as a
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if sys.version_info < (3, 11):
    raise unittest.SkipTest("持续核验需要 Python 3.11+")
from guard import retry_proxy as m


class GuardTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        async def echo(r, w):
            try:
                while data := await r.read(1024):
                    w.write(data)
                    await w.drain()
            finally:
                w.close()

        self.echo = await a.start_server(echo, "127.0.0.1", 0)
        self.addAsyncCleanup(self.echo.wait_closed)
        self.addCleanup(self.echo.close)
        self.cfg = ("192.0.2.1", 12323, b"test", "192.0.2.1")
        self.source = self.cfg
        self.answer = (
            None if self._testMethodName == "test_startup_closed" else self.cfg[3]
        )
        self.calls = 0
        self.delay = 0

        async def fake_probe(cfg):
            await a.sleep(self.delay)
            if self.answer is None:
                raise ConnectionError()
            return self.answer

        async def fake_tunnel(cfg, host, port):
            self.calls += 1
            return await a.open_connection(
                "127.0.0.1", self.echo.sockets[0].getsockname()[1]
            )

        p = patch.multiple(
            m,
            probe=fake_probe,
            config=lambda: self.source,
            tunnel=fake_tunnel,
            TIMEOUT=0.35,
            INTERVAL=0.2,
            MAX_AGE=0.75,
            IDLE=0.6,
        )
        p.start()
        self.addCleanup(p.stop)
        self.g = m.Guard(self.cfg)
        self.server = await a.start_server(self.g.handle, "127.0.0.1", 0)
        self.bg = [a.create_task(f()) for f in [self.g.monitor, self.g.watchdog]]
        self.clients = []

    async def asyncTearDown(self):
        self.server.close()
        for c in self.clients:
            c.close()
        await a.wait_for(self.server.wait_closed(), 2)
        for t in self.bg:
            t.cancel()
        await a.gather(*self.bg, return_exceptions=True)

    async def get(self):
        r, w = await a.open_connection(
            "127.0.0.1", self.server.sockets[0].getsockname()[1]
        )
        self.clients.append(w)
        w.write(b"CONNECT example.org:443 HTTP/1.1\r\n\r\n")
        h = await a.wait_for(r.readuntil(b"\r\n\r\n"), 2)
        return r, w, h

    async def established(self):
        r, w, h = await self.get()
        self.assertIn(b"200", h)
        w.write(b"working")
        self.assertEqual(await r.readexactly(7), b"working")
        return r, w

    async def cut(self, r):
        self.assertEqual(await a.wait_for(r.read(1), 1.5), b"")
        self.assertFalse(self.g.allowed())

    async def test_mismatch_and_recovery(self):
        r, w = await self.established()
        self.answer = "192.0.2.99"
        await self.cut(r)
        self.assertEqual(self.g.state, "IP_MISMATCH")
        self.g.next_check = 0
        _, _, h = await self.get()
        self.assertIn(b"503", h)
        self.assertEqual(self.calls, 1)
        self.answer = self.cfg[3]
        self.g.next_check = 0
        await self.established()

    async def test_disconnect(self):
        r, w = await self.established()
        self.answer = None
        await self.cut(r)

    async def test_expired(self):
        r, w = await self.established()
        self.bg[0].cancel()
        await self.cut(r)

    async def test_config_changed(self):
        r, w = await self.established()
        self.source = None
        await self.cut(r)

    async def test_timeout(self):
        r, w = await self.established()
        self.delay = 1
        await self.cut(r)

    async def test_sleep_jump(self):
        r, w = await self.established()
        self.g.wall_until -= 3600
        w.write(b"after-sleep")
        await self.cut(r)

    async def test_forced_status_no_downgrade(self):
        await self.established()
        self.g.last_check -= 10
        self.answer = "192.0.2.9"
        self.assertFalse(await self.g.admission(True))
        self.assertFalse(self.g.status()["ok"])

    async def test_cannot_keep_pending_tunnel(self):
        signal = a.Event()

        async def pending(*args):
            signal.set()
            await a.sleep(10)

        with patch.object(m, "tunnel", pending):
            job = a.create_task(self.get())
            await a.wait_for(signal.wait(), 1)
            self.answer = "192.0.2.5"
            with self.assertRaises((a.IncompleteReadError, ConnectionResetError)):
                await a.wait_for(job, 1)
            await a.sleep(0.05)
            self.assertFalse(self.g.connecting)

    async def test_startup_closed(self):
        self.g.next_check = 0
        r, w, h = await self.get()
        self.assertIn(b"503", h)
        self.assertEqual(self.calls, 0)

    async def test_resume_idle(self):
        await a.sleep(0.9)
        self.assertEqual(self.g.state, "IDLE")
        await self.established()

    async def test_bad_config(self):
        with tempfile.TemporaryDirectory() as temp:
            src = Path(temp) / "config"
            pin = Path(temp) / "pin"
            pin.write_text(json.dumps(dict(host="1.1.1.1", port=12323, ip="1.1.1.1")))
            src.write_text(
                json.dumps(
                    dict(
                        host="1.1.1.1",
                        port=12323,
                        expected_ip="1.1.1.2",
                        local_proxy="http://127.0.0.1:8121",
                        username="u",
                        password="p",
                    )
                )
            )
            pin.chmod(0o600)
            src.chmod(0o600)
            with patch.multiple(m, CONFIG=src, PIN=pin):
                with self.assertRaises(ValueError):
                    original_config()


original_config = m.config


class DropTest(unittest.IsolatedAsyncioTestCase):
    async def test_still_valid_no_direct_fallback(self):
        exits = []

        async def upstream(r, w):
            try:
                await r.readuntil(b"\r\n\r\n")
                w.write(b"HTTP/1.1 200 OK\r\n\r\n")
                await w.drain()
                exits.append(w)
                while data := await r.read(4096):
                    w.write(data)
                    await w.drain()
            except (OSError, EOFError):
                pass
            finally:
                w.close()

        ip = "127.0.0.1"
        proxy = await a.start_server(upstream, ip, 0)
        cfg = (ip, proxy.sockets[0].getsockname()[1], b"test", "192.0.2.1")
        guard = m.Guard(cfg)
        guard.change("VERIFIED")
        guard.until = m.clock() + m.MAX_AGE
        guard.wall_until = m.time.time() + m.MAX_AGE
        guard.ready.set()
        server = await a.start_server(guard.handle, ip, 0)
        client_port = server.sockets[0].getsockname()[1]
        real = a.open_connection
        attempts = []

        async def tracked(h, p, *args, **kw):
            attempts.append((h, p))
            if (h, p) != cfg[:2]:
                raise AssertionError("unapproved destination")
            return await real(h, p, *args, **kw)

        async def connect():
            r, w = await real(ip, client_port)
            w.write(b"CONNECT test.invalid:443 HTTP/1.1\r\n\r\n")
            await w.drain()
            return r, w, await a.wait_for(r.readuntil(b"\r\n\r\n"), 10)

        with (
            patch.object(m, "config", lambda: cfg),
            patch.object(a, "open_connection", tracked),
        ):
            r, w, head = await connect()
            self.assertIn(b"200", head)
            w.write(b"echo")
            self.assertEqual(await r.readexactly(4), b"echo")
            proxy.close()
            for remote in exits:
                remote.transport.abort()
            self.assertFalse(await a.wait_for(r.read(1), 2))
            w.close()
            await a.wait_for(proxy.wait_closed(), 2)
            attempts.clear()
            r, w, head = await connect()
            self.assertTrue(guard.allowed())
            self.assertIn(b"503", head)
            self.assertEqual(set(attempts), {cfg[:2]})
            w.close()
        server.close()
        await server.wait_closed()
