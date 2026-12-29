"""Ask the installed 8121 gateway for a live verification, with no direct fallback."""

from datetime import datetime

from launch import status

if __name__ == "__main__":
    result = status()
    print(
        "核验时间",
        datetime.fromtimestamp(result["verified_at"])
        .astimezone()
        .isoformat(timespec="seconds"),
    )
    print("活动连接", result["active"], "检测间隔（秒）", result["interval"])
    print("此结果仅覆盖网关。请另在专用 Chrome 资料中核对实际出口。")
