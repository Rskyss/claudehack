import json
import os
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path

if sys.version_info < (3, 11):
    raise unittest.SkipTest("持续核验需要 Python 3.11+")

from guard import install


class InstallTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="Demo Home ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / ".config/claude-residential"
        self.root.mkdir(parents=True, mode=0o700)
        self.cfg = self.root / "residential.json"
        self.d = dict(
            host="8.8.8.8",
            port=3128,
            username="mock-user",
            password="fixture-secret",
            expected_ip="8.8.4.4",
            local_proxy="http://127.0.0.1:8121",
        )
        self.cfg.write_text(json.dumps(self.d))
        self.cfg.chmod(0o600)
        self.link = self.home / ".local/bin/claude"
        self.link.parent.mkdir(parents=True)
        self.native = self.home / ".local/share/claude/versions/2.0.0"
        self.native.parent.mkdir(parents=True)
        self.native.touch(mode=0o700)
        self.link.symlink_to(self.native)

    def stage(self, repin=False):
        return install.stage(self.home, sys.executable, repin)

    def test_clean_home_and_upgrade(self):
        first = self.stage()
        self.assertTrue((first / "native-link").is_symlink())
        self.assertFalse(self.link.is_symlink())
        self.assertTrue(os.access(self.link, os.X_OK))
        plist = self.home / "Library/LaunchAgents/local.claude-residential-retry.plist"
        self.assertEqual(
            plistlib.loads(plist.read_bytes())["ProgramArguments"][-1],
            str(self.root / "retry_proxy.py"),
        )
        self.assertEqual((self.root / "gateway.pin").stat().st_mode & 0o777, 0o600)
        self.assertTrue(
            (self.home / "Applications/ClaudeHack/claude-proxy/manifest.json").is_file()
        )
        self.assertNotIn("fixture-secret", (self.root / "gateway.pin").read_text())
        second = self.stage()
        self.assertNotEqual(first, second)
        self.assertEqual(json.loads(self.cfg.read_text()), self.d)
        for f in self.home.rglob("*"):
            if f.is_file() and f != self.cfg:
                self.assertNotIn(b"fixture-secret", f.read_bytes())

    def test_changed_ip_needs_consent(self):
        self.stage()
        self.d["expected_ip"] = "9.9.9.9"
        self.cfg.write_text(json.dumps(self.d))
        with self.assertRaises(ValueError):
            self.stage()
        self.stage(True)
        self.assertEqual(
            json.loads((self.root / "gateway.pin").read_text())["ip"], "9.9.9.9"
        )

    def test_permissions(self):
        self.cfg.chmod(0o644)
        with self.assertRaises(ValueError):
            self.stage()
        self.assertTrue(self.link.is_symlink())

    def test_unmanaged_cli_untouched(self):
        self.link.unlink()
        self.link.write_text("my launcher")
        with self.assertRaises(ValueError):
            self.stage()
        self.assertEqual(self.link.read_text(), "my launcher")

    def test_placeholder_config(self):
        with self.assertRaises(ValueError):
            install.route(
                json.loads(
                    (
                        Path(__file__).resolve().parents[1]
                        / "config/residential.example.json"
                    ).read_text()
                )
            )

    def test_rendered_wrappers(self):
        import subprocess

        install.stage(self.home, "/path with space/it's python", False)
        for f in [
            self.root / "bin/claude",
            self.link,
            *list((self.home / install.APP).glob("*.command")),
        ]:
            self.assertNotIn("__PYTHON__", f.read_text())
            subprocess.run(["/bin/bash", "-n", str(f)], check=True)
        self.assertEqual(
            (self.root / "outbound.sb").read_bytes(),
            (install.HERE / "outbound.sb").read_bytes(),
        )

    def test_init(self):
        from unittest.mock import patch

        self.cfg.unlink()
        mask = os.umask(0o077)
        try:
            with (
                patch("builtins.input", side_effect=["8.8.8.8", "3128", "8.8.4.4", ""]),
                patch("getpass.getpass", side_effect=["fixture", "secret"]),
                patch.object(sys.stdin, "isatty", return_value=True),
            ):
                install.init(self.home)
                with self.assertRaises(ValueError):
                    install.init(self.home)
            self.assertEqual(install.private_file(self.cfg)["username"], "fixture")
        finally:
            os.umask(mask)


class ListenerTest(unittest.TestCase):
    def test_only_job_pid_on_loopback(self):
        job = "service = {\n\tpid = 200\n}"
        self.assertTrue(install.match_listener(job, "p200\nf7\nn127.0.0.1:8121\n"))
        for bad in (
            "p201\nf7\nn127.0.0.1:8121\n",
            "p200\nn*:8121",
            "",
            "p200\nn127.0.0.1:8121\np201\nn*:8121",
        ):
            self.assertFalse(install.match_listener(job, bad))
