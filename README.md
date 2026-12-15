# 日常 Claude · WSL2 原生版

`main` 用于在本机项目里运行官方 Claude Code。输入 `claude`，启动器先用专用 HTTP 监听向 Anthropic 做匿名 TLS 握手，并在 Mihomo 中核对实际连接的入站和固定 VPS 节点。通过后使用当前 WSL 的 HOME、工作目录和工具。需要独立网络空间时使用单独维护的 [claude-bwrap 分支](https://github.com/Embracecactus/wsl-agent-privacy/tree/claude-bwrap)。

## 从这里开始

1. 在 Windows 的 Clash Verge Rev 选择固定节点，给当前订阅加上 Claude 专用监听。按使用场景选择 Rule、系统代理与 TUN。[Clash 配置与模式对照](claude-native/references/network.md) · [可复制的订阅扩展脚本](claude-native/network/clash-verge.js)
2. 在普通 WSL2 终端安装 `claude-native`，填写本机配置，启用 PATH，再从实际项目目录启动。[WSL2 安装、验收与撤销](claude-native/references/setup.md)

| 使用场景 | Clash 建议 | 可验证的范围 |
| --- | --- | --- |
| 只有 Claude 需要固定 VPS | Rule；TUN 可关；系统代理按其他 Windows 应用需要设置 | `claude --guard-check` 核对专用监听到固定节点的实际连接 |
| Windows 应用也要遵循系统代理 | Rule；系统代理开；TUN 按需 | 其他应用通过普通监听时按自己的规则分流 |
| 下载器、构建工具等忽略代理变量 | Rule；需要接管时开启 TUN 和自动路由，按需要启用四个服务后缀的规则及 DNS 策略 | 实际进入 TUN 且识别出目标的连接可命中规则；用该应用的连接核对 |

原生进程与宿主共用网络和系统时区文件。遵守代理变量的程序会使用专用端口。需要保证 Linux 子进程直接 IP 和 DNS 都受阻时，请选隔离分支。[隔离版安装](https://github.com/Embracecactus/wsl-agent-privacy/tree/claude-bwrap)

日常可用 `claude --guard-check` 显示检测结果，`claude --version` 检查官方程序。`claude-local` 是同一原生入口的别名。已有正常工作的宿主入口可以继续使用。[开发日志与历史版本](CHANGELOG.md) · [配置复验](checks/README.md)

## 按需摘要与诊断

在 WSL 终端运行 `claude --guard-summary` 查看用法。`claude-local` 也支持这些命令。

| 目的 | 命令 |
| --- | --- |
| 看最近五次提交的文件数和增删行数 | `claude --guard-summary git` |
| 统计含错误或警告关键词的行数 | `claude --guard-summary log < build.log` |
| 按类别统计 Claude 或 Codex 会话的消息和工具调用 | `claude --guard-summary history < session.jsonl` |
| 检查本地配置、程序和用户级隐私设置 | `claude --doctor` |
| 额外核验专用出口，输出 JSON | `claude --doctor --live --json` |

摘要只输出固定字段和统计量。日志和会话只读取指定输入。常规命令仍可输出原文，分享前请确认自己选择了合适的输出。

诊断默认不联网，显式加 `--live` 或 `--full` 时才检查线路。原生版的 `--full` 与 `--live` 检查范围相同，隔离检查显示为不适用。三种诊断均可加 `--json`。普通启动行为不变。[诊断范围和返回值](claude-native/references/setup.md#摘要和诊断范围)

## 可选命令检查

原生入口 `claude` 和 `claude-local` 可在 Bash 或 PowerShell 执行前检查常见的代理改写。拦截时钩子只返回固定提示，具体原因可在本机查看。默认关闭。[开启、查看和撤销](claude-native/references/setup.md#可选命令检查)
