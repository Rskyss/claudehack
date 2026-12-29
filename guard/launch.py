import http.client
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def status(force=True):
    client = http.client.HTTPConnection("127.0.0.1", 8121, timeout=20)
    try:
        client.request("GET", "/_guard/verify" if force else "/_guard/status")
        res = client.getresponse()
        if res.status != 200:
            raise ConnectionError()
        result = json.loads(res.read(1024))
        if (
            result["state"] != "VERIFIED"
            or result["ok"] is not True
            or result["valid_seconds"] < 1
        ):
            raise ConnectionError()
        print("住宅出口已核验，持续检测已启用。", file=sys.stderr)
        return result
    except Exception:
        sys.exit("住宅网关不可用或出口未通过核验。请稍后重试。")
    finally:
        client.close()


def native():
    folder = Path.home() / ".local/share/claude/versions"
    versions = [
        p
        for p in folder.iterdir()
        if re.fullmatch(r"\d+\.\d+\.\d+", p.name)
        and not p.is_symlink()
        and p.is_file()
        and os.access(p, os.X_OK)
    ]
    if not versions:
        sys.exit("找不到本机 Claude Code。")
    path = max(versions, key=lambda p: tuple(map(int, p.name.split("."))))
    requirement = 'anchor apple generic and certificate leaf[subject.OU] = "Q6L2SF6YDW" and identifier "com.anthropic.claude-code"'
    subprocess.run(
        ["/usr/bin/codesign", "--verify", "--strict", "-R=" + requirement, str(path)],
        check=True,
    )
    return str(path)


if __name__ == "__main__":
    exe = native()
    if sys.argv[1:] not in (["--version"], ["-v"], ["--help"], ["-h"]):
        status(True)
    os.execv(exe, [exe, *sys.argv[1:]])
