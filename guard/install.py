"""macOS per-user installer for the optional continuous gateway. Preview by default."""

import argparse
import getpass
import ipaddress
import json
import os
import plistlib
import re
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
LABEL = "local.claude-residential-retry"
LOCAL = "http://127.0.0.1:8121"
APP = Path("Applications/ClaudeHack")
ROOT = Path(".config/claude-residential")
AGENT = Path("Library/LaunchAgents") / (LABEL + ".plist")
CLI = Path(".local/bin/claude")


def route(d):
    if not isinstance(d, dict) or d.get("local_proxy") != LOCAL:
        raise ValueError("local_proxy 必须为 " + LOCAL)
    for key in ("host", "expected_ip"):
        try:
            ip = ipaddress.IPv4Address(str(d.get(key)))
        except ValueError:
            raise ValueError(key + " 需要公网 IPv4 地址") from None
        if not ip.is_global or ip.is_multicast or str(ip) != d[key]:
            raise ValueError(key + " 需要公网 IPv4 地址，不能使用文档示例")
    if type(d.get("port")) is not int or not 1 <= d["port"] <= 65535:
        raise ValueError("端口必须为 1–65535 的整数")
    for key in ("username", "password"):
        v = d.get(key)
        if (
            not isinstance(v, str)
            or not v.strip()
            or "REPLACE_ME" in v
            or (key == "username" and ":" in v)
        ):
            raise ValueError("请在私有配置文件中填写有效的 " + key)
    return dict(host=d["host"], port=d["port"], ip=d["expected_ip"])


def private_file(path):
    mode = path.lstat()
    if (
        not stat.S_ISREG(mode.st_mode)
        or mode.st_uid != os.getuid()
        or stat.S_IMODE(mode.st_mode) != 0o600
    ):
        raise ValueError(f"{path} 必须是当前用户所有的普通文件且权限为 0600")
    return json.loads(path.read_text(encoding="utf-8"))


def init(home):
    root = home / ROOT
    check_dir(root, home)
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    path = root / "residential.json"
    if path.exists() or path.is_symlink():
        raise ValueError("已有配置，未覆盖。直接运行预检。")
    if not sys.stdin.isatty():
        raise ValueError("请在本地交互终端中填写凭据。")
    d = json.loads((REPO / "config/residential.example.json").read_text())
    d.update(
        host=input("代理服务器 IPv4 > ").strip(),
        port=int(input("HTTP 端口 > ")),
        expected_ip=input("已独立确认的固定出口 IPv4 > ").strip(),
        username=getpass.getpass("代理账号（隐藏输入）> "),
        password=getpass.getpass("代理密码（隐藏输入）> "),
        expires_at=input("到期日 YYYY-MM-DD（可留空）> ").strip(),
    )
    route(d)
    with path.open("x", encoding="utf-8") as f:
        json.dump(d, f, indent=2)
    print("已生成本机配置。请运行预检。")


def check_dir(path, home):
    while path != home:
        if path.is_symlink() or (
            path.exists() and (not path.is_dir() or path.stat().st_uid != os.getuid())
        ):
            raise ValueError(f"目录冲突或非本人所有，已停止：{path}")
        path = path.parent


def plan(home, python, repin):
    root = home / ROOT
    check_dir(root, home)
    if not root.exists() or not (root / "residential.json").exists():
        raise ValueError("缺少配置。首次使用请运行 python3 guard/install.py --init")
    if stat.S_IMODE(root.stat().st_mode) != 0o700:
        raise ValueError(
            "配置目录需要 0700 权限。请运行 chmod 700 ~/.config/claude-residential"
        )
    pin = route(private_file(root / "residential.json"))
    lock = root / "gateway.pin"
    if lock.exists() and private_file(lock) != pin and not repin:
        raise ValueError(
            "地址或端口与旧锁定值不同。核实供应商信息后再显式使用 --repin。"
        )
    cli = home / CLI
    if cli.is_symlink():
        target = cli.resolve(strict=True)
        if (
            target.parent != (home / ".local/share/claude/versions").resolve()
            or not target.is_file()
        ):
            raise ValueError("检测到其他版本管理器的 Claude 入口，已停止。")
    elif (
        not cli.is_file()
        or cli.stat().st_size > 4096
        or cli.read_bytes() != (HERE / "direct").read_bytes()
    ):
        raise ValueError("需要官方原生 Claude Code 入口，已有自定义启动器不会被替换。")
    template = REPO / "macos/launchd" / (LABEL + ".plist")
    service = plistlib.loads(template.read_bytes())
    service["ProgramArguments"] = [python, "-I", "-B", str(root / "retry_proxy.py")]
    for k in ["StandardErrorPath", "StandardOutPath"]:
        service[k] = str(root / "retry_proxy.log")

    def rendered(name):
        return (
            (HERE / name)
            .read_text()
            .replace("__PYTHON__", shlex.quote(python))
            .encode()
        )

    files = {
        ROOT / "gateway.pin": (json.dumps(pin).encode(), 0o600),
        ROOT / "bin/claude": (rendered("claude"), 0o700),
        CLI: ((HERE / "direct").read_bytes(), 0o700),
        APP / "启动 Claude Code.command": (rendered("start.command"), 0o700),
        APP / "检查 Claude 住宅出口.command": (rendered("check.command"), 0o700),
        AGENT: (plistlib.dumps(service), 0o600),
    }
    for name in ("launch.py", "outbound.sb", "check.py", "retry_proxy.py"):
        files[ROOT / name] = ((HERE / name).read_bytes(), 0o600)
    for name in ("claude-a", "claude-b"):
        files[ROOT / "bin" / name] = ((REPO / "bin" / name).read_bytes(), 0o700)
    for folder, names in [
        (
            REPO / "extension",
            [
                "manifest.json",
                "rules.json",
                "background.js",
                "shield.js",
                "icon128.png",
            ],
        ),
        (HERE / "claude-proxy", ["manifest.json", "gateway.js"]),
    ]:
        for name in names:
            files[APP / folder.name / name] = ((folder / name).read_bytes(), 0o600)
    for rel in files:
        dst = home / rel
        check_dir(dst.parent, home)
        if rel != CLI and (dst.is_symlink() or (dst.exists() and not dst.is_file())):
            raise ValueError(f"拒绝覆盖非普通文件：{dst}")
    return files


def stage(home, python, repin=False):
    files = plan(home, python, repin)
    backup = Path(tempfile.mkdtemp(prefix="before-guard-", dir=home / ROOT))
    print("备份目录", backup)
    for rel in files:
        dst = home / rel
        if dst.is_symlink():
            (backup / "native-link").symlink_to(os.readlink(dst))
        elif dst.exists():
            (backup / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, backup / rel)
    for rel, (data, mode) in files.items():
        dst = home / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=dst.parent, delete=False) as f:
            f.write(data)
        os.chmod(f.name, mode)
        os.replace(f.name, dst)
    return backup


def match_listener(job_info, listeners):
    pid = re.search(r"(?m)^\s*pid = (\d+)[ \t]*$", job_info)
    fields = listeners.splitlines()
    return bool(
        pid
        and [v for v in fields if v.startswith("p")] == ["p" + pid.group(1)]
        and [v for v in fields if v.startswith("n")] == ["n127.0.0.1:8121"]
    )


def listener_ok(job):
    job_info = subprocess.run(
        ["/bin/launchctl", "print", job], capture_output=True, text=True
    )
    listeners = subprocess.run(
        ["/usr/sbin/lsof", "-nP", "-iTCP:8121", "-sTCP:LISTEN", "-Fpn"],
        capture_output=True,
        text=True,
    )
    return job_info.returncode == listeners.returncode == 0 and match_listener(
        job_info.stdout, listeners.stdout
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--init", action="store_true", help="交互创建本机凭据，不覆盖已有配置"
    )
    group.add_argument("--apply", action="store_true", help="备份并安装，重启用户网关")
    parser.add_argument(
        "--repin", action="store_true", help="明确接受已核实的新地址或端口"
    )
    args = parser.parse_args()
    if sys.platform != "darwin" or os.getuid() == 0 or sys.version_info < (3, 11):
        raise ValueError("请在 macOS 普通用户下使用 Python 3.11+，不要使用 sudo")
    os.umask(0o077)
    home = Path.home()
    if args.init:
        init(home)
        return
    python = sys.executable
    files = plan(home, python, args.repin)
    subprocess.run(
        [
            "/usr/bin/sandbox-exec",
            "-f",
            str(HERE / "outbound.sb"),
            python,
            "-I",
            "-B",
            str(HERE / "launch.py"),
            "--version",
        ],
        check=True,
    )
    domain = f"gui/{os.getuid()}"
    job = domain + "/" + LABEL

    def ctl(*args, check=True):
        return subprocess.run(
            ["/bin/launchctl", *args],
            stdout=subprocess.DEVNULL,
            stderr=None if check else subprocess.DEVNULL,
            check=check,
        )

    loaded = ctl("print", job, check=False).returncode == 0
    if not loaded or not listener_ok(job):
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", 8121))
            except OSError:
                raise ValueError(
                    "8121 正在被其他进程占用，未替换文件。请先核实端口归属。"
                ) from None
    print("预检通过。将备份并写入以下文件，重启 8121 网关。")
    for rel in files:
        print("  ~/" + str(rel))
    if not args.apply:
        print("仅预检，未安装。确认后加 --apply。")
        return
    stage(home, python, args.repin)
    if loaded:
        ctl("bootout", job)
    ctl("bootstrap", domain, str(home / AGENT))
    for _ in range(20):
        if listener_ok(job):
            break
        time.sleep(0.25)
    else:
        raise ValueError("8121 未启动，请检查 retry_proxy.log，勿改用直连。")
    subprocess.run([str(home / APP / "检查 Claude 住宅出口.command")], check=True)
    print("本机网关核验通过。请按文档在专用 Chrome 资料中加载两个扩展并核对出口。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit("操作未完成。" + str(exc))
