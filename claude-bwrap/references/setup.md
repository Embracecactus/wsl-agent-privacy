# 在 WSL2 安装和验收 claude-bwrap

## 准备

在普通 WSL2 终端准备官方 Linux ELF 版 Claude Code、系统 Python 3.10+、PyYAML（Debian/Ubuntu 为 `python3-yaml`）、CA 证书、iproute2，以及支持用户和网络命名空间的修复版非 setuid bubblewrap。启动器要求上游 0.12.0 或更新版本，并检查二进制及父目录权限。也支持 `/usr/local/libexec/wsl-agent-guard/bwrap`。Claude 的受管更新还使用 `gpg` 和 `gpgv`。[Bubblewrap 修复公告](https://github.com/containers/bubblewrap/security/advisories/GHSA-pxhw-h44j-8pfx) · [Claude 官方安装](https://code.claude.com/docs/en/setup)

准备能从 WSL 通过 `127.0.0.1` 到达的 Mihomo HTTP 监听。Windows Clash 搭配 WSL 镜像网络，或同一 WSL 内运行 Mihomo，均可使用。若有可用的 Claude 专用监听，沿用同一个端口和节点；首次部署时把下面的条目合并到当前订阅的 `listeners`，并将占位符换成自己的具体出站节点。启动器要求节点服务器为 IP 地址，并直接连接该节点。对 Linux 隔离的验收不需要切换 Windows 的系统代理、模式或 TUN。[Mihomo 监听器](https://wiki.metacubex.one/config/inbound/listeners/) · [WSL 网络](https://learn.microsoft.com/windows/wsl/networking) · [Verge 持久扩展配置步骤](https://github.com/Embracecactus/wsl-agent-privacy/blob/main/claude-native/references/network.md)

~~~yaml
listeners:
  - {name: claude-private, type: http, listen: 127.0.0.1, port: 17897, proxy: CLAUDE_FIXED_NODE}
~~~

## 安装与配置

~~~bash
git clone --branch claude-bwrap --single-branch https://github.com/Embracecactus/wsl-agent-privacy.git claude-bwrap-src
cd claude-bwrap-src
/usr/bin/python3 -I claude-bwrap/install.py --target claude
guard="$HOME/.claude/skills/claude-bwrap/scripts/guard.py"
/usr/bin/python3 -I "$guard" init
~~~

隔离版沿用其早期分发配置 `~/.config/wsl-agent-privacy/config.json`。已有该文件时跳过 `init`，直接核对原配置，保留账号和历史。日常原生分支使用单独的 `~/.config/claude-native/`。

| 本机字段 | 填写内容 |
| --- | --- |
| `ports.claude`、`nodes.claude` | 当前监听端口和固定节点名，与 Mihomo 一致。样例保留原版可选 Codex 字段；只用 Claude 时将其端口保留为另一个不同的值即可 |
| `rendered_profile` | 核心实际加载的生成配置在 WSL 可读的绝对路径。含凭据的订阅、配置和 secret 保存在本机 |
| `executables.claude` | 厂商原生链接，通常是 `~/.local/bin/claude`。自更新的签名校验使用官方 versions 布局 |
| `controller` | Windows 例为 `{"windows_pipe":"verge-mihomo"}`，按本机管道名填写。Linux 可用 `{"unix_socket":"/absolute/path/to/controller.sock"}` 或本地 HTTP 端口和凭据文件。需要凭据时在同一对象加入 `secret_file`，指向权限 0600 的本机文件 |
| `timezone`、`locale` | 私有进程与其系统时区文件所用的值，分发默认 `Etc/UTC` 和 `C.UTF-8` |
| `project_roots` | 需要在家目录之外运行时，加入具体业务项目的绝对路径。会话对当前工作项目有写权限 |

在 Windows PowerShell 运行以下命令可以列出正在运行的 Verge 核心管道，将对应实例的名称填入 `windows_pipe`。一次实机检查发现，生成 YAML 中的管道值与运行实例名称不同；以后若预检在 Clash 重启后失败，可先核对这里。

~~~powershell
[IO.Directory]::GetFiles('\\.\pipe\') |
    ForEach-Object { ($_ -split '\\')[-1] } |
    Where-Object { $_ -match '^verge-mihomo($|-)' }
~~~

## 验收与日常命令

~~~bash
/usr/bin/python3 -I "$guard" check claude
/usr/bin/python3 -I "$guard" entries
export PATH="$HOME/.local/share/claude-bwrap/bin:$PATH"
hash -r
type -a claude-bwrap
claude-bwrap --self-test
claude-bwrap --version
~~~

自检应显示 `proxy_tls: verified`，直接 IPv4、IPv6、UDP DNS 均无路由，临时关闭的测试监听拒绝连接。每次启动会匿名核对监听和真实节点链，中继为新连接最多复用最近 15 秒的成功复核。首次在准备给它使用的项目中运行 `claude-bwrap`。希望新终端也能使用时，把上面的 PATH 行保存至个人 shell 配置。已用日常版的机器上，`type -a claude` 与 `type -a claude-bwrap` 可分别确认两个入口。

## 会话、更新与撤销

私有 HOME 位于 `~/.local/state/wsl-agent-privacy/claude`。从早期隔离版迁移时复用已有目录；新安装首次启动可能需要登录。当前业务目录以相同路径挂载。需要 WSLg 或限定的 Windows 工具时，逐项查看相应配置。[会话与权限](sessions.md) · [Windows 工具](windows.md)

手动升级用 `claude-bwrap update` 或 `claude-bwrap upgrade`。受管流程核对官方签名和校验和，成功后切换厂商链接，再从同一命令检查版本。若已有其他宿主维护器接管厂商链接，升级沿用该维护器的流程。[官方签名](https://code.claude.com/docs/en/setup#binary-integrity-and-code-signing)

撤销时从 shell 配置移除这个分支的 PATH 行并新开终端。在保留的同版本检出中执行 `python3 -I claude-bwrap/install.py --target claude --remove` 可移除内容匹配的 Skill。配置和私有会话目录单独保留。

## 摘要和诊断范围

诊断读取隔离私有 HOME 对应的 `~/.local/state/wsl-agent-privacy/claude/.claude/settings.json`。配置文件缺失、无法确认 `syncClaudeAiPlugins` 与 `syncClaudeAiSkills` 均为 `false`，或 `env` 中的已知隐私开关存在冲突时，诊断返回 1。该检查只报告用户级设置，未核对项目和组织策略。不会改写配置、登录、下载或修复 CLI。普通启动不要求先通过诊断。官方 `doctor` 子命令仍交给 Claude。

本地检查核对分发配置的基础字段、可执行文件和用户设置。只有显式实测才核对生成的代理配置、监听器和出口。`--full` 在前置检查通过后追加一次隔离自检，包含隔离内的摘要命令。诊断通过返回 0，有问题返回 1，参数错误返回 2。

Git 摘要从当前提交沿第一父提交回溯，重命名按删除和新增计算。日志统计匹配关键词的行数，不能据此确定构建结果。同一行可兼有警告和错误。会话摘要的 `ignored` 包含元数据和未支持的记录。超过 1 MiB 的行或格式损坏的记录计入 `skipped`，存在跳过行或整个会话无法识别时返回 1。统计量也可能暴露工作规模。若需要隐藏内容，请在原文进入对话前选用摘要。

## 可选命令检查

在启动器配置 `~/.config/wsl-agent-privacy/config.json` 顶层添加 `"command_guard": true`，与 `ports` 同级。下次用 `claude-bwrap` 启动时生效。移除该字段或设为 `false`，新会话即恢复默认行为。

启动器通过 `--settings` 为本次会话传入 `PreToolUse` 钩子，使用已配置的 Claude 监听端口。启动器在同一份临时设置中保留既有代理环境。它不会改写用户的 `settings.json` 或自动配置 Codex。已有同类钩子时请先核对，避免重复执行或由其他钩子返回详细原因。

检查涵盖 Bash 和 PowerShell 中常见的清空、替换代理和指定直连的写法。对 `env` 或 `printenv` 输出用 `grep` 或 `rg` 匹配带行首锚点的代理键名时，支持只判断存在、只统计行数及指定的 `sed` 或 `cut` 脱敏写法。钩子拒绝时仅返回一句固定提示。要看最近一次记录，请在自己的 WSL 终端运行下列命令。

~~~bash
/usr/bin/python3 -I "$HOME/.claude/skills/claude-bwrap/scripts/guard.py" last-denial
~~~

记录保存在隔离版的 `~/.local/state/wsl-agent-privacy/claude/.claude` 目录。`.guard-last-denial` 只保存最近一次原因编号，权限为 `0600`。记录失败仍会拒绝命令，旧记录可能保留。同一用户权限下的进程可读取记录。不要把本机诊断输出自动附到对话中。

这是基于命令文本的辅助检查，依赖客户端执行钩子。模型生成的命令、其他钩子的输出和获准执行的命令输出仍可能进入会话。检查无法覆盖任意脚本或所有读取环境变量的方式，仍需保留原有权限限制和网络防护。
