# Claude 防护开发日志

日期取自当时的会话结论、实验回执和分发提交。2026-11-18 的 `fa3f00a` 是 GitHub 上首个可检出的分发快照。此前各阶段按留存源码或实测记录回溯。现场回执保存在原工作区，仓库只收录通用源码和验证结论。

## 2026-12-15 可选命令检查

详细的拦截原因可能随工具结果进入下一轮请求。启动器增加默认关闭的 `command_guard`，启用后只返回统一的拒绝提示，本地可用 `guard.py last-denial` 查看原因。检查区分了已遮住值的代理存在性查询和实际赋值，也区分了 curl 的请求方法与代理选项。原生入口与别名保持不变。Clash 扩展脚本回归通过。

通过 27 项 Python 测试、DNS 样例和本机回环代理检查。用 Claude Code 2.1.347 和离线模拟服务核对了放行及拒绝两种请求，原始工具命令仍会出现在对话中，钩子未附带具体原因。两种顺序均验证了安装、重复安装、入口共存、诊断与移除。含 13 个文件的 ZIP 重复构建一致，SHA-256 为 `8de3759e362d19d7a38eac87ec6190a64bad583ef5c6a7667f76afd05e70bff2`。

用 `git log -1 --format=%H --grep="^Add optional private command denials to claude-native$"` 定位本次提交，前一版为 `a5d40dc4d96d`。[使用说明](README.md#可选命令检查) · [复验](checks/README.md#命令检查回归)

## 2026-12-14 按需内容摘要与诊断

排障时可以用 `claude --guard-summary` 只分享 Git 改动量、日志计数或指定会话的统计，避免附带原文。`claude --doctor` 默认检查本机，显式加 `--live` 或 `--full` 才实测线路，也可加 `--json`。`claude` 与 `claude-local` 继续使用原生模式。原生检查明确标出隔离自检不适用。

本分支通过 18 项 Python 回归、DNS 样例和本机回环代理检查。Clash 扩展脚本回归通过。两种安装顺序均验证了入口、重复安装、摘要、诊断与移除。线路测试使用模拟响应，未调用模型。12 个文件的 ZIP 重复构建结果一致，本次 SHA-256 为 `5b82dd3d1829abe8f483331c89155653f0b8133c6046b4cb9ec3868c3783fb7b`。

从本分支用 `git log -1 --format=%H --grep="^Add opt-in content summaries and diagnostics to claude-native$"` 查到本次提交，前一版为 `6149a05daaba`。[使用说明](README.md#按需摘要与诊断) · [复验](checks/README.md#摘要与诊断回归)

| 日期 | 当时要解决的问题 | 实现与验证 |
| --- | --- | --- |
| 2026-11-01 至 11-03 | 让本地 Claude 使用指定的 VPS，同时继续操作 WSL 项目。 | 早期入口在宿主检查 Mihomo 专用监听和一次真实 TLS 连接的节点链，然后启动官方 CLI。Windows 登录浏览器逐步改用独立 Chrome 配置。这个阶段靠程序遵守代理。 |
| 11-04 至 11-06 | 区分代理断线、工具输出包含本机信息，以及 Windows 子程序没有继承代理。 | 用测试代理和独立进程验证断线及环境继承，为服务域名配置固定分流和 DNS。工具输出脱敏做过隔离实验，日常入口继续使用原生 CLI。 |
| 11-08 至 11-12 | 复核 DNS 实际路径和同机开发工具的影响。 | 对照 DNS 配置与解析实验，修正早期 IPv6 判断，单独检查 QNX/QEMU 与 Windows 工具的网络。宿主原生进程仍具有当前用户的文件权限。 |
| 11-16 至 11-17 | 给可能忽略代理的 Linux 工具提供可验证的断线阻断。 | 引入 bwrap 网络命名空间，沙盒内仅有回环，公网访问经宿主中继和固定节点。保留浏览器及 USB ADB 的限定接口。通过代理连通、直接 IP/DNS 阻断和退出清理检查，另行修复原生更新后的入口切换。 |
| 11-18 | 交互终端、PATH 和旧入口的保护范围不同，宿主 HOME 的授权也需要收紧。 | 统一隔离启动，使用私有 HOME、修复版 bubblewrap、固定监听与节点双重核对，以及进程内时区检查。宿主 CLI、DNS 和专用 Chrome 分项验收。此日建立首个独立 GitHub 分发快照。 |
| 11-19 至 11-22 | 日常工作需要历史会话、工具链、素材和本机设备。 | 现场版陆续验证只读共享会话、选择性登录、Windows 串口查询及 CUDA。Windows Sandbox PowerShell 在 11-21 的回执中仍未通过两端客户端验收。现场扩展分别记录，分发包采用独立配置。 |
| 11-23 | 日常任务频繁遇到目录和工具限制，需要恢复本地使用体验并保留强隔离。 | 普通 `claude` 和 `claude-local` 使用宿主原生 CLI，继续做固定节点预检。`claude-bwrap` 保留硬隔离。现场在官方 Claude Code 2.1.330 进程中核对宿主网络、挂载、PID 命名空间、工作目录、历史目录及 Windows 程序可见性。交互式 Bash、PATH 和两个显式入口均成功返回版本。bwrap 的代理、直接 IP 和 DNS 阻断自检通过。本次未发送模型消息。 |

### 两个长期维护分支

2026-11-23 将日常版留在默认分支 `main`，隔离版从 11-18 的原始隔离提交建立 `claude-bwrap` 分支。两边各有自己的安装器、PATH 目录、README 和开发日志，可以独立提交与打包。日常版注册 `claude` 和 `claude-local`；隔离版只注册 `claude-bwrap`。日常版补入 WSL2、Verge 扩展脚本、Rule / Global / Direct、系统代理及 TUN 的配置与验收。独立 Mihomo 核心完成三种模式及断线对照。Windows 实机检查补充了按运行实例查管道的做法，并修正了控制器按字符串比较节点名长度的问题。[日常版安装](claude-native/references/setup.md) · [Clash 模式与实测](claude-native/references/network.md) · [隔离版日志](https://github.com/Embracecactus/wsl-agent-privacy/blob/claude-bwrap/CHANGELOG.md)

### 可以取回的源码

- **引入 bwrap 前的宿主入口**保存了原生启动器和 Windows 代理桥接。归档这两个文件时，逐字节核对了早期实验目录和宿主迁移前的源文件。它们代表引入 bwrap 前最后留存的实现，现场监听、账号配置和浏览器资料另行保管。[原生启动器](reference/pre-bwrap/claude_guard.py) · [Windows 桥接](reference/pre-bwrap/windows_bridge.ps1)
- **首个已发布的 bwrap 分发版**可用 `git show fa3f00a:README.md` 阅读说明，用 `git show fa3f00a:wsl-agent-privacy/scripts/guard.py` 提取当时的入口。各项验证覆盖的范围见[措施与验收记录](PROTECTION.md)。
- **已发布的历史标签**中，`claude-pre-bwrap-archive` 标记早期源码归档提交，`claude-bwrap-2026-11-18` 对应原分发提交，`claude-native-2026-11-23` 对应双入口版。可用 `git diff claude-bwrap-2026-11-18..claude-native-2026-11-23` 比较分发代码。继续开发时切换到对应的长期分支。[历史标签](https://github.com/Embracecactus/wsl-agent-privacy/tags)
- **现场加固版本**还保留了 11-18 至 11-22 的八个按内容摘要命名的运行包。11-23 逐包重算，八个摘要都与目录名相符，当前 bwrap 包含 12 个与现场源码一致的文件。包索引和宿主回执在本地项目维护。
