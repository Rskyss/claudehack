<div align="center">

![ClaudeHack — Local proxy toolkit for macOS](docs/assets/banner.svg)

**面向 macOS 的本地代理与域名分流工具集**

让指定站点使用明确的代理出口，让日常流量继续遵循原有网络设置。

![Repository: v0.3.3](https://img.shields.io/badge/repository-v0.3.3-182b40?style=flat-square)
![Platform: macOS](https://img.shields.io/badge/platform-macOS-182b40?style=flat-square)
![Python: 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?style=flat-square)
![Dependencies: Python standard library](https://img.shields.io/badge/dependencies-stdlib-4b7861?style=flat-square)
![Chrome extension: v2.4.0](https://img.shields.io/badge/extension-v2.4.0-c98769?style=flat-square)

[安装方式](#安装方式) · [工作原理](#工作原理) · [快速开始](#快速开始) · [项目结构](#项目结构) · [验证与测试](#验证与测试) · [能力边界](#能力边界)

</div>

---

## 项目概览

ClaudeHack 将 **HTTP CONNECT 网关、SOCKS5 分流、PAC、Chrome 扩展与 CLI 出口校验** 组合为一套可检查、可维护的本地网络工具。适用于需要为 Claude 及相关站点配置固定代理出口，同时保留日常网络使用方式的 macOS 环境。

仓库提供源码、配置示例、服务模板与离线回归测试。实际代理凭据、账号资料、浏览器用户数据和运行日志均不包含在仓库中。

| 能力 | 实现方式 |
| :--- | :--- |
| **按域名分流** | PAC 与 SOCKS5 分流器使用 91 个保护域名后缀、10 个豁免子域（含 Muse / Meta AI） |
| **代理失败时拒绝请求** | 命中保护名单的 PAC 结果不含 `DIRECT`；网关配置无效时拒绝新连接 |
| **连接重试与清理** | 错峰并发、渐进退避，并处理超时后的迟到连接和转发失败资源回收 |
| **浏览器环境设置** | Chrome 扩展在匹配页面设置美式英语和美东时间，并限制非代理 WebRTC UDP；时间设置有兼容性限制，见能力边界 |
| **CLI 启动校验** | 启动前检查实际出口，注入代理环境变量，提供独立配置目录入口 |
| **macOS 常驻运行** | 提供 launchd 模板及由 root 管理的代理守护程序部署方案 |
| **AI 辅助部署与真机自检** | 提供面向外部 AI 的[安装与体检指南](docs/AI安装指南.md)及 `bin/env-check` 真机环境自检工具 |

## 安装方式

**这是包含 Chrome 插件的源码项目。** 你可以只安装插件，也可以在 macOS 上部署完整代理环境；如果你不熟悉命令行，也可以直接复制下方口令交给你的 AI 助手代为安装与体检。

| 你的目标 | 应该怎么安装 | 需要什么 |
| :--- | :--- | :--- |
| **非技术普通用户：让 AI 帮我装好并检查** | 复制下方 **AI 安装口令** 发给 Claude Code / Cursor / Codex 等 AI 工具，由 AI 按 [AI 安装指南](docs/AI安装指南.md) 交互式部署并跑真机自检 | 本地 AI 工具、Chrome；若装完整代理环境需 macOS、Python 与自备上游代理 |
| 只使用插件的网页语言和 WebRTC 设置 | 按下方 **A：只安装 Chrome 插件** 加载 `extension` 文件夹 | Chrome；无需 Python 或运行代理服务 |
| 使用本项目的指定代理出口和域名分流 | 按 **B：完整代理环境** 部署服务、填写上游配置并设置 PAC；插件按 A 单独加载 | macOS、Python、自备可用的上游代理 |
| 已经装好并正常使用 | 继续使用现有环境，可随时运行 `python3 bin/env-check` 做真机环境自检 | 无需重新安装或重复启动服务 |

### 非技术用户：一键复制给 AI 助手的安装口令

如果你不熟悉终端命令，把本仓库下载解压（或提供仓库地址 `https://github.com/Rskyss/claudehack`）后，直接把下面这段话发给你的本地 AI 助手：

```text
请先阅读这个仓库里的 docs/AI安装指南.md，按照里面的步骤帮我在电脑上完成“本地代理 + 浏览器分流与护盾插件”的全环境整理。需要我提供上游代理地址、端口、账号、密码的地方请直接用中文问我；安装完成后请运行 bin/env-check 帮我做一次真机环境体检并告诉我结果。
```

**插件不包含住宅 IP，也不负责配置 PAC 或代理。** 只安装插件，网页仍使用浏览器原有网络出口；完整的网络分流需要本地服务与代理配置配合。

### 住宅代理准备与验证

1. 已有可用的 HTTP 住宅代理可直接使用；没有的话，可自行选择供应商，例如 [IPRoyal 静态住宅代理](https://iproyal.com/static-residential-proxies/)（付费，购买条件以官网为准），购买后可在[管理页面](https://dashboard.iproyal.com/me/products/static-residential-proxies)查看信息。
2. 告诉 AI 你需要配置代理；准备好代理地址、端口、账号和密码。优先通过本机私密配置文件提供密码，不要将凭据上传到仓库或公开分享。
3. 配置后让 AI 运行环境自检，再用实际使用 Claude 的 Chrome 窗口打开 [IPPure Claude 检测](https://ippure.com/claude)，查看 Claude 出口 IP 是否符合预期，以及页面显示的网络和浏览器环境提示。IPPure 是第三方检测，结果仅供参考，不能保证免验证码或身份验证。

## 工作原理

```mermaid
flowchart LR
    Browser[浏览器] --> PAC[PAC 域名规则]
    PAC -->|保护域名| Gateway[HTTP 网关 · 8121]
    PAC -->|默认路由| SOCKS[SOCKS5 分流 · 8687]
    SOCKS -->|保护域名| Gateway
    SOCKS -->|其他域名| Default[系统默认网络]
    PAC -.->|默认路由的 DIRECT 回退| Default
    CLI[Claude CLI 包装器] -->|出口校验与代理配置| Gateway
    Gateway --> Upstream[配置的上游代理]
    Upstream --> Destination[目标站点]
```

**保护范围由名单决定。** 普通网站及明确豁免的子域继续使用系统默认网络。PAC 服务监听 `127.0.0.1:8899`；三个本地服务均只监听回环地址。

## 快速开始

> [!NOTE]
> 以下步骤用于新环境的手动配置。已有环境运行正常时，无需重复安装或重置浏览器。

### A. 只安装 Chrome 插件

1. 打开 [仓库首页](https://github.com/Rskyss/claudehack)，点击绿色 **Code → Download ZIP**。
2. 解压 ZIP，找到解压目录中的 **`extension` 文件夹**。通常路径为 `claudehack-main/extension/`，里面应直接包含 `manifest.json`。
3. 把解压目录放在你准备长期保留的位置。在要使用插件的 Chrome 配置文件中，打开 `chrome://extensions`。
4. 打开右上角的 **开发者模式**，点击 **加载已解压的扩展程序**。
5. 选择 **`extension` 文件夹**。不要选择 ZIP 文件、整个 `claudehack-main` 项目目录或单独的 `manifest.json` 文件。
6. 确认扩展列表出现 **Claude 美区住宅安全护盾**、版本 **2.4.0**，处于启用状态，且没有加载错误；重新加载希望应用设置的网页。

加载后请保留该文件夹。移动或删除它可能导致扩展无法加载。后续更新文件后，在扩展管理页面点击该扩展的刷新按钮，再刷新目标网页。

这条路线只需安装浏览器插件；下方三个 Python 服务属于完整代理路线，无需为了加载插件而运行。语言和美东时间设置作用于匹配页面及已实现的 API；WebRTC 策略作用于安装扩展的整个 Chrome 配置文件，该配置文件内其他网页也共用这项策略。具体范围见[能力边界](#能力边界)。

### B. 完整代理环境（macOS）

选择这条路线时，先准备可用的上游 HTTP 代理及其凭据。以下命令用于本地代理服务；插件依照 A 路线单独安装。

#### 1. 准备环境

| 依赖 | 用途 |
| :--- | :--- |
| macOS | 运行环境；系统服务模板使用 launchd |
| Python 3.9+ | 运行代理服务与回归测试，无需安装第三方 Python 依赖 |
| Chrome | 使用浏览器扩展时需要 |
| Swift 编译器 | 仅在编译可选的 macOS 代理守护 helper 时需要 |
| Node.js | 仅用于可选的扩展 JavaScript 语法检查 |

```sh
git clone https://github.com/Rskyss/claudehack.git
cd claudehack
```

#### 2. 安装本地文件

```sh
mkdir -p "$HOME/.config/claude-residential/bin"
chmod 700 "$HOME/.config/claude-residential"
cp gateway/*.py gateway/proxy.pac "$HOME/.config/claude-residential/"
cp bin/* "$HOME/.config/claude-residential/bin/"
chmod +x "$HOME/.config/claude-residential/bin/"*

# 配置已存在时保留原文件。
if [ ! -e "$HOME/.config/claude-residential/residential.json" ]; then
  (umask 077; cp config/residential.example.json "$HOME/.config/claude-residential/residential.json")
fi
chmod 600 "$HOME/.config/claude-residential/residential.json"
```

#### 3. 配置上游代理

编辑 `~/.config/claude-residential/residential.json`，填写自己的代理信息。完整示例见 [`residential.example.json`](config/residential.example.json)。

| 字段 | 说明 |
| :--- | :--- |
| `host` / `port` | 上游 HTTP 代理地址与端口 |
| `username` / `password` | 上游代理凭据 |
| `expected_ip` | CLI 启动时要求匹配的公网出口 IP |
| `local_proxy` | CLI 使用的本地代理地址，默认 `http://127.0.0.1:8121` |
| `timezone` / `locale` | 维护记录；扩展使用代码中固定的美东时区和美式英语，CLI 设置见启动脚本 |
| `expires_at` | 到期日记录，当前不触发自动提醒或按日期拦截 |

示例中的 `203.0.113.10` 是文档专用地址，不能用于真实联网。`0600` 权限限制文件访问，并不代表凭据经过加密。

#### 4. 启动并检查出口

在**三个独立终端**中分别运行以下命令；也可按后文配置 launchd 常驻服务。

```sh
# 终端 A：HTTP / CONNECT 网关
python3 "$HOME/.config/claude-residential/retry_proxy.py"

# 终端 B：SOCKS5 分流
python3 "$HOME/.config/claude-residential/split_proxy.py"

# 终端 C：PAC 服务
python3 "$HOME/.config/claude-residential/pac_server.py"
```

通过网关查询出口，并与自己的 `expected_ip` 对照：

```sh
curl --noproxy '' --proxy http://127.0.0.1:8121 https://api.ipify.org
```

#### 5. 接入浏览器或 CLI

**浏览器**

使用 PAC 地址 `http://127.0.0.1:8899/proxy.pac?v=8`。插件按上面的 A 路线单独加载；加载插件这一步不会自动设置 PAC。

需要强制 PAC 时，由管理员在 Chrome 的 `ProxySettings` 中配置以下字段，并保留已有的其他管理策略：

| 字段 | 值 |
| :--- | :--- |
| `ProxyMode` | `pac_script` |
| `ProxyPacMandatory` | `true` |
| `ProxyPacUrl` | `http://127.0.0.1:8899/proxy.pac?v=8` |

**Claude CLI**

包装器默认调用 `$HOME/.local/bin/claude`。确认底层 CLI 已安装，再把包装器目录放在 PATH 前面：

```sh
export PATH="$HOME/.config/claude-residential/bin:$PATH"
```

`claude-a`、`claude-b` 分别使用独立的 Claude 配置目录。`--help` 与 `--version` 不执行联网检查；回归测试无需安装或登录 Claude。

> **外部机器人 / 后台服务防绕过提醒**：非交互 shell、飞书/Telegram 机器人、自动化脚本与 `launchd` 服务不会自动读取 `~/.zshrc`。若由第三方程序或 AI 代为部署，必须显式调用 `$HOME/.config/claude-residential/bin/claude`（严禁写死 `$HOME/.local/bin/claude`），同时配置 `~/.zshrc` 与 `~/.zshenv`、`launchd` 中显式设置 `HOME` 且将门禁目录排在 `PATH` 第一位，并用 `/usage` 验证返回时区为 `America/New_York`。完整规则与 AI 口令见 [docs/AI安装指南.md](docs/AI安装指南.md#36-外部程序--机器人--launchd-调用-claude-cli-防绕过规则ai-必读)。

## 项目结构

| 路径 | 职责 |
| :--- | :--- |
| [`gateway/retry_proxy.py`](gateway/retry_proxy.py) | HTTP / CONNECT 网关，端口 `8121` |
| [`gateway/split_proxy.py`](gateway/split_proxy.py) | SOCKS5 域名分流，端口 `8687` |
| [`gateway/proxy.pac`](gateway/proxy.pac) | 浏览器自动代理规则 |
| [`gateway/pac_server.py`](gateway/pac_server.py) | 本地 PAC 服务，端口 `8899` |
| [`extension/`](extension/) | Chrome 扩展 v2.4.0 |
| [`bin/`](bin/) | Claude CLI 包装器、配置目录入口与真机环境自检工具 [`bin/env-check`](bin/env-check) |
| [`config/`](config/) | 脱敏配置示例 |
| [`macos/`](macos/) | 守护脚本、Swift helper 源码模板与 launchd 模板 |
| [`docs/AI安装指南.md`](docs/AI安装指南.md) | 面向外部 AI 助手的交互式安装、浏览器分流挂载与真机体检指南 |
| [`tests/`](tests/) | 离线回归测试 |

## macOS 常驻部署

常驻运行使用 [`macos/launchd/`](macos/launchd/) 中的模板。模板需要填写实际路径，仓库不会自动覆盖或启用系统服务。

<details>
<summary><strong>LaunchAgent：以普通用户身份运行三个本地服务</strong></summary>

替换三个 LaunchAgent 模板中的占位符：

| 占位符 | 替换内容 |
| :--- | :--- |
| `__USER_HOME__` | 用户目录的绝对路径 |
| `__PYTHON__` | Python 3.9+ 可执行文件的绝对路径 |

用 `plutil -lint` 检查替换后的 plist，再安装到该用户的 `~/Library/LaunchAgents/`。保持服务以普通用户身份运行。

</details>

<details>
<summary><strong>可选 LaunchDaemon：在系统代理被覆盖时恢复 PAC</strong></summary>

如果已有 VPN 会覆盖系统 PAC，可使用 [`proxy-guard.sh`](macos/proxy-guard.sh) 配合 Swift helper。

1. 替换 [`install-proxy.swift.template`](macos/install-proxy.swift.template) 中的 `__USER_HOME__`，在普通用户权限下编译。
2. 由管理员将脚本和编译结果复制到 `/Library/PrivilegedHelperTools/local.claude-residential/`，不使用指向用户目录的软链接。
3. 安装 [`local.claude-residential-proxy-guard.plist`](macos/launchd/local.claude-residential-proxy-guard.plist)，核对路径并通过 `plutil -lint` 检查后启用。

| 对象 | 所有者 / 权限 |
| :--- | :--- |
| helper 目录、脚本和二进制 | `root:wheel` / `0755`，普通用户不可写 |
| LaunchDaemon plist | `root:wheel` / `0644` |
| `/var/log/claude-residential-proxy-guard.log` | `root:wheel` / `0600` |

helper 从用户目录读取 PAC 作为配置数据，但 root 执行的脚本和二进制必须放在受保护的系统目录。更新 helper 后也应重新由管理员安装。

</details>

## 验证与测试

### 1. 真机环境自检（检查当前机器是否配置就绪）

部署完成后，运行以下命令检查本机 `residential.json` 权限与有效性、三个本地服务端口、系统 PAC 挂载状态、扩展文件完整性以及实际代理出口 IP：

```sh
# 完整真机自检（含通过 127.0.0.1:8121 核验实际公网出口 IP）
python3 bin/env-check

# 仅检查本机配置、服务监听与系统 PAC 挂载，不发起外网请求
python3 bin/env-check --offline
```

### 2. 仓库代码离线回归测试

完整代码测试需要 Python 3 和 Node.js 22 或更新版本（日期回归使用 Node 的 Blob / Object URL 与隔离执行环境）。

```sh
# 离线回归测试：不读取真实凭据、不访问外网
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v

# 可选语法检查
node --check extension/shield.js
bash -n macos/proxy-guard.sh
```

### 已记录的验收

以下是 **2026-10-31 至 2026-11-03 的本机验证记录**，不是持续集成或实时服务状态。

| 检查 | 结果与范围 |
| :--- | :--- |
| 全量 unittest（2026-11-03） | **33 项通过**；含网关、扩展时间回归、推送钩子、五处名单一致性及 `env-check` 环境自检测试 |
| 网关回归测试（2026-10-31） | **9 项通过**；覆盖配置异常、热加载、正常隧道、重试上限、迟到连接和异常清理 |
| HTTP / HTTPS 出口 | 临时与正式网关的出口核验通过 |
| Stripe 脚本请求 | HTTP `200` |
| Claude / Persona 命令行探测 | TLS 连接成功，HTTP `403`；仅能确认传输连通，不能视为账号或支付验证通过 |
| root 守护程序 | 可执行文件迁至 root 管理目录，运行状态与权限验收通过 |

<details>
<summary><strong>维护修复记录</strong></summary>

- **配置错误回退**：配置缺失、损坏或必要字段无效时拒绝新连接，移除源码内置备用凭据。
- **连接资源清理**：竞速结束与成功 socket 移交共用锁，避免调用方退出后的迟到连接失去所有者；转发异常时关闭已取得的上游连接。
- **特权执行路径**：root 守护脚本与 helper 迁入 root 管理目录，日志迁至系统日志目录。

本次维护保留原有分流名单、端口、并发数、重试次数、超时参数和扩展行为。公开源码仅将机器路径改为用户目录或模板占位符，并使用示例地址替代实际出口。

</details>

## 能力边界

这套工具解决的是本地路由、配置管理与连接可靠性问题。使用时需要了解以下边界：

- **域名覆盖**：只有已列入名单且实际使用这些代理组件的请求受规则约束。新增第三方域名和银行验证页面不保证覆盖。
- **配置文件隔离**：Chrome 独立配置文件提供存储层面的逻辑隔离，不等于独立硬件或操作系统。
- **时间及 Worker 覆盖**：扩展改写匹配页面部分日期、时区和语言接口；部分非 module 的 blob/data Worker 仅改写部分时间接口，未覆盖外部 URL Worker 和 module Worker。时间构造、修改和读取等接口可能不一致，网页显示和功能可能受影响，不能保证无时区泄露。
- **CLI 隔离**：启动前出口检查与代理环境变量不等于操作系统级网络隔离，也不保证所有子进程都遵循代理设置。外部程序（如飞书机器人、IDE 插件、launchd 服务）若绕过 `~/.config/claude-residential/bin/claude` 直接调用 `~/.local/bin/claude`，住宅出口核验与美东时区锁定均不会生效。
- **平台认证**：网络连通或第三方 IP 评分不能证明平台不会要求 KYC、验证码或银行卡认证。手机内购也不能被承诺为免 KYC 通道；账单地址应使用发卡行登记的真实地址。

## 开发与版本规范

维护本项目请先阅读 [AGENTS.md](AGENTS.md) 和 [开发进度跟踪](docs/开发进度跟踪.md)，再按 [开发规范](docs/开发规范.md) 执行需求确认、最小修改、测试、独立复查和发布。

主干采用“一个版本，一个提交”，标题使用 `vX.Y 一句话主题`，正文按新增、优化和修复分组。完整的历史验证见 [维护验收记录](docs/维护验收记录.md)；`v0.1` 保留此前两条非版本提交，详见 [版本发布记录](docs/版本发布记录.md)。

首次 clone 后启用本地提交标题检查：

```sh
git config core.hooksPath .githooks
```

钩子不替代用户授权、测试或验收，也不限制 API 写入；使用连接器发布时仍需执行相同规则。

## 参考资料

- [Claude · Identity verification](https://support.claude.com/en/articles/14328960-identity-verification-on-claude)
- [Stripe · Card verification checks](https://docs.stripe.com/disputes/prevention/verification)

---

<div align="center">

<sub>本地配置 · 明确分流 · 可复查的验证记录</sub>

</div>
