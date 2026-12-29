#!/usr/bin/env python3
"""Private CONNECT gateway. New tunnels and live traffic share one IP lease."""

import asyncio as aio
import base64
import ipaddress
import json
import os
import ssl
import stat
import time
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "residential.json"
PIN = ROOT / "gateway.pin"
INTERVAL, TIMEOUT, MAX_AGE = 12, 12, 24
IDLE = 90
TLS = ssl.create_default_context(
    cafile="/etc/ssl/cert.pem" if Path("/etc/ssl/cert.pem").is_file() else None
)
TLS.minimum_version = ssl.TLSVersion.TLSv1_2
clock = time.monotonic


def log(msg):
    print(datetime.now().astimezone().isoformat(timespec="seconds"), msg, flush=True)


def config():
    for path in (CONFIG, PIN):
        s = path.lstat()
        if (
            not stat.S_ISREG(s.st_mode)
            or s.st_uid != os.getuid()
            or stat.S_IMODE(s.st_mode) != 0o600
        ):
            raise ValueError("unsafe config")
    d = json.loads(CONFIG.read_text())
    pin = json.loads(PIN.read_text())
    host = str(ipaddress.IPv4Address(d["host"]))
    if (
        not ipaddress.ip_address(host).is_global
        or ipaddress.ip_address(host).is_multicast
        or not ipaddress.IPv4Address(d["expected_ip"]).is_global
        or ipaddress.IPv4Address(d["expected_ip"]).is_multicast
        or type(d["port"]) is not int
        or not 1 <= d["port"] <= 65535
        or (host, d["port"], d["expected_ip"]) != (pin["host"], pin["port"], pin["ip"])
        or d["local_proxy"] != "http://127.0.0.1:8121"
        or not all(
            isinstance(d[k], str) and d[k].strip() for k in ("username", "password")
        )
    ):
        raise ValueError("unapproved route")
    token = base64.b64encode((d["username"] + ":" + d["password"]).encode())
    return host, d["port"], token, pin["ip"]


def abort(w):
    if w is not None:
        with suppress(Exception):
            w.transport.abort()


async def tunnel(cfg, host, port):
    # A literal pinned IPv4 address is the only destination of outbound sockets.
    target = (f"[{host}]" if ":" in host else host) + ":" + str(port)
    request = (
        f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n".encode("ascii")
        + b"Proxy-Authorization: Basic "
        + cfg[2]
        + b"\r\n\r\n"
    )
    winner = None
    event = aio.Event()

    async def worker(index):
        nonlocal winner
        await aio.sleep(index * 0.12)
        for n in range(12):
            if event.is_set():
                return
            w = None
            try:
                async with aio.timeout(6):
                    r, w = await aio.open_connection(cfg[0], cfg[1])
                    w.write(request)
                    await w.drain()
                    head = await r.readuntil(b"\r\n\r\n")
                    status = head.split(b"\r\n", 1)[0].split()
                    if (
                        status[0] in (b"HTTP/1.0", b"HTTP/1.1")
                        and status[1] == b"200"
                        and not event.is_set()
                    ):
                        winner = r, w
                        w = None
                        event.set()
                        return
            except (OSError, EOFError, IndexError, aio.LimitOverrunError):
                pass
            finally:
                abort(w)
            await aio.sleep(min(0.08 * (n + 1), 0.35))

    tasks = [aio.create_task(worker(i)) for i in range(3)]
    try:
        async with aio.timeout(16):
            while not event.is_set() and not all(t.done() for t in tasks):
                try:
                    await aio.wait_for(event.wait(), 0.1)
                except TimeoutError:
                    pass
        if winner is None:
            raise ConnectionError("upstream unavailable")
        return winner
    except BaseException:
        if winner:
            abort(winner[1])
        raise
    finally:
        for t in tasks:
            t.cancel()


async def probe_once(cfg, backup=False):
    host = "www.cloudflare.com" if backup else "api.ipify.org"
    path = "/cdn-cgi/trace" if backup else "/"
    limit = 4096 if backup else 64
    r, w = await tunnel(cfg, host, 443)
    try:
        await w.start_tls(TLS, server_hostname=host, ssl_handshake_timeout=6)
        nonce = os.urandom(8).hex()
        w.write(
            f"GET {path}?check={nonce} HTTP/1.1\r\nHost: {host}\r\nCache-Control: no-cache\r\nConnection: close\r\n\r\n".encode()
        )
        await w.drain()
        h = await r.readuntil(b"\r\n\r\n")
        if h.split(b"\r\n", 1)[0].split()[1] != b"200":
            raise ValueError("invalid probe status")
        headers = {
            k.lower(): v.strip().lower()
            for k, v in (row.split(b":", 1) for row in h.split(b"\r\n")[1:] if row)
        }
        if headers.get(b"transfer-encoding") == b"chunked":
            body = b""
            while True:
                n = int((await r.readline()).split(b";")[0], 16)
                if n == 0:
                    break
                if n < 0 or len(body) + n > limit:
                    raise ValueError()
                body += await r.readexactly(n)
                if await r.readexactly(2) != b"\r\n":
                    raise ValueError()
        elif b"content-length" in headers:
            n = int(headers[b"content-length"])
            if not 0 < n <= limit:
                raise ValueError()
            body = await r.readexactly(n)
        else:
            body = b""
            while len(body) <= limit:
                chunk = await r.read(limit + 1)
                if not chunk:
                    break
                body += chunk
            if len(body) > limit:
                raise ValueError()
        if backup:
            values = [line[3:] for line in body.splitlines() if line.startswith(b"ip=")]
            if len(values) != 1:
                raise ValueError()
            body = values[0]
        return str(ipaddress.ip_address(body.decode("ascii").strip()))
    finally:
        abort(w)


async def probe(cfg):
    # Both attempts always use the pinned upstream. Never retry a mismatching IP.
    async def delayed():
        await aio.sleep(2)
        return await probe_once(cfg, backup=True)

    tasks = [aio.create_task(probe_once(cfg)), aio.create_task(delayed())]
    try:
        waiting = set(tasks)
        while waiting:
            done, waiting = await aio.wait(waiting, return_when=aio.FIRST_COMPLETED)
            values = [
                t.result() for t in done if not t.cancelled() and not t.exception()
            ]
            if values:
                return next((ip for ip in values if ip != cfg[3]), values[0])
        raise ConnectionError("no verified response")
    finally:
        for t in tasks:
            t.cancel()
        await aio.gather(*tasks, return_exceptions=True)


class Guard:
    def __init__(self, cfg):
        self.cfg = cfg
        self.state = "STARTING"
        self.active = {}
        self.until = 0
        self.wall_until = 0
        self.last_used = clock()
        self.next_check = 0
        self.ready = aio.Event()
        self.wake = aio.Event()
        self.gen = 0
        self.last_check = 0
        self.pending = 0
        self.connecting = set()

    def change(self, state):
        if state != self.state:
            log("gate " + state)
        self.state = state

    def block(self, reason):
        self.gen += 1
        self.change(reason)
        self.until = self.wall_until = 0
        for client, remote in list(self.active.items()):
            abort(client)
            abort(remote)
        self.active.clear()
        for job in self.connecting:
            job.cancel()
        self.ready.set()

    def allowed(self):
        if self.state != "VERIFIED":
            return False
        mono_left = self.until - clock()
        wall_left = self.wall_until - time.time()
        if min(mono_left, wall_left) <= 0 or abs(mono_left - wall_left) > 1.5:
            self.block("EXPIRED")
            return False
        return True

    def approved_config(self):
        try:
            return config() == self.cfg
        except Exception:
            return False

    async def watchdog(self):
        while True:
            self.allowed()
            if not self.approved_config() and self.state != "CONFIG_BLOCKED":
                self.block("CONFIG_BLOCKED")
            await aio.sleep(0.25)

    async def monitor(self):
        while True:
            self.wake.clear()
            if not self.active and not self.pending and clock() - self.last_used > IDLE:
                self.block("IDLE")
                await self.wake.wait()
            delay = self.next_check - clock()
            if delay > 0:
                try:
                    await aio.wait_for(self.wake.wait(), delay)
                    continue
                except TimeoutError:
                    pass
            if not self.approved_config():
                self.block("CONFIG_BLOCKED")
                self.next_check = clock() + 3
                continue
            if not self.allowed():
                self.ready.clear()
                self.change("CHECKING")
            start, wall, generation = clock(), time.time(), self.gen
            try:
                measured = await aio.wait_for(probe(self.cfg), TIMEOUT)
                if measured != self.cfg[3]:
                    self.block("IP_MISMATCH")
                elif not self.approved_config():
                    self.block("CONFIG_BLOCKED")
                elif (
                    generation != self.gen
                    or clock() - start >= TIMEOUT
                    or abs((time.time() - wall) - (clock() - start)) > 1.5
                ):
                    self.block("EXPIRED")
                else:
                    self.until = start + MAX_AGE
                    self.wall_until = wall + MAX_AGE
                    self.last_check = time.time()
                    self.change("VERIFIED")
                    self.ready.set()
            except Exception as e:
                self.block("PROBE_FAILED_" + type(e).__name__)
            self.next_check = (
                max(clock() + 0.25, start + INTERVAL) if self.allowed() else clock() + 4
            )

    async def admission(self, refresh=False):
        self.last_used = clock()
        self.pending += 1
        try:
            valid = self.allowed()
            if not valid or (refresh and time.time() - self.last_check > 2):
                if self.state == "IDLE" or (refresh and valid):
                    self.next_check = 0
                self.ready.clear()
                self.wake.set()
                await aio.wait_for(self.ready.wait(), TIMEOUT + 6)
            return self.allowed() and self.approved_config()
        finally:
            self.pending -= 1

    async def relay(self, r, w, gen):
        while True:
            buf = await aio.wait_for(r.read(65536), 1800)
            if not buf or gen != self.gen or not self.allowed():
                return
            w.write(buf)
            await w.drain()

    def status(self):
        ok = self.allowed()
        return dict(
            ok=ok,
            state=self.state,
            active=len(self.active),
            verified_at=int(self.last_check),
            valid_seconds=max(0, int(self.until - clock())),
            interval=INTERVAL,
            timeout=TIMEOUT,
        )

    async def handle(self, r, w):
        remote = None
        pipes = []
        started = False
        try:
            head = await aio.wait_for(r.readuntil(b"\r\n\r\n"), 20)
            first, *lines = head[:-4].split(b"\r\n")
            method, uri, version = first.decode("ascii").split()
            if method == "GET" and uri in ("/_guard/status", "/_guard/verify"):
                if uri.endswith("/verify") and not await self.admission(True):
                    raise ConnectionError()
                data = json.dumps(self.status()).encode()
                w.write(
                    b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nCache-Control: no-store\r\nConnection: close\r\nContent-Length: "
                    + str(len(data)).encode()
                    + b"\r\n\r\n"
                    + data
                )
                await w.drain()
                return
            connect = method == "CONNECT"
            u = urlsplit("//" + uri if connect else uri)
            if (
                not u.hostname
                or u.username is not None
                or (not connect and u.scheme != "http")
            ):
                raise ValueError()
            host, port = u.hostname, u.port or (443 if connect else 80)
            if any(ord(c) < 33 or ord(c) > 126 for c in host):
                raise ValueError()
            if not await self.admission():
                raise ConnectionError()
            gen = self.gen
            self.active[w] = None
            job = aio.create_task(tunnel(self.cfg, host, port))
            self.connecting.add(job)
            try:
                rr, remote = await job
            finally:
                self.connecting.discard(job)
            if gen != self.gen or not self.allowed() or w.is_closing():
                return
            self.active[w] = remote
            started = True
            if connect:
                w.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
                await w.drain()
            else:
                path = (u.path or "/") + ("?" + u.query if u.query else "")
                rem = [f"{method} {path} {version}".encode()]
                rem.extend(
                    line
                    for line in lines
                    if not line.lower().startswith(
                        (b"proxy-authorization:", b"proxy-connection:")
                    )
                )
                remote.write(b"\r\n".join(rem) + b"\r\n\r\n")
                await remote.drain()
            pipes = [
                aio.create_task(self.relay(r, remote, gen)),
                aio.create_task(self.relay(rr, w, gen)),
            ]
            await aio.wait(pipes, return_when=aio.FIRST_COMPLETED)
        except Exception:
            if not started and not w.is_closing():
                with suppress(Exception):
                    w.write(
                        b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"
                    )
                    await w.drain()
        finally:
            if w in self.active:
                self.last_used = clock()
            self.active.pop(w, None)
            for p in pipes:
                p.cancel()
            if pipes:
                await aio.gather(*pipes, return_exceptions=True)
            abort(remote)
            w.close()


async def main():
    g = Guard(config())
    server = await aio.start_server(g.handle, "127.0.0.1", 8121)
    try:
        async with server:
            await aio.gather(g.monitor(), g.watchdog(), server.serve_forever())
    finally:
        g.block("STOPPED")


if __name__ == "__main__":
    aio.run(main())
