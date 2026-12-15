# 在 WSL2 使用日常 Claude

## 让 WSL 连到专用监听

先在 Clash Verge Rev 中应用当前订阅的专用监听，示例端口为 `127.0.0.1:17897`。[Clash 配置](network.md)

- **Windows 上运行 Clash，WSL 使用镜像网络。** 在 WSL 运行 `wslinfo --networking-mode` 查看支持该命令的 WSL 版本。Windows 11 22H2 及以上的镜像网络支持从 Linux 用 IPv4 localhost 连接 Windows 服务。
- **WSL 使用 NAT。** Windows 宿主和 Linux 的 localhost 各自独立。可把 Mihomo 部署在这个 WSL 实例，使用 Linux 回环监听和本地控制器。也可在支持的 Windows 上将 `networkingMode=mirrored` 合并到 `%UserProfile%\.wslconfig` 的 `[wsl2]` 段。本启动器核对回环监听和实际连接的源端口，直接填 Windows 网关地址不满足该接口。改 WSL 网络模式会影响该机的 WSL2 发行版；保存工作后再从 PowerShell 运行 `wsl --shutdown` 使修改生效。[Microsoft WSL 网络](https://learn.microsoft.com/windows/wsl/networking) · [.wslconfig](https://learn.microsoft.com/windows/wsl/wsl-config)

在 WSL 验证回环 TCP。成功只表示端口可连接，固定节点由后面的 guard 再验证。

~~~bash
python3 -c 'import socket; socket.create_connection(("127.0.0.1", 17897), 3).close(); print("localhost OK")'
~~~

## 安装与绑定

需要已安装的官方 Linux 原生 Claude Code、系统 Python 3.10+、PyYAML 和系统 CA 证书。Windows 命名管道方案还使用 WSL 互操作及 Windows PowerShell。分发版使用单独的 PATH 目录，厂商的原生链接由官方安装器维护。[Claude Code 安装](https://code.claude.com/docs/en/setup) · [官方代理配置](https://code.claude.com/docs/en/network-config)

~~~bash
git clone --branch main --single-branch https://github.com/Embracecactus/wsl-agent-privacy.git claude-native-src
cd claude-native-src
/usr/bin/python3 -I claude-native/install.py --target claude
guard="$HOME/.claude/skills/claude-native/scripts/guard.py"
/usr/bin/python3 -I "$guard" init
~~~

在 `~/.config/claude-native/config.json` 中填以下值。文件由安装流程以仅当前用户可读写的权限创建。已有配置可直接编辑。

| 字段 | 填写内容 |
| --- | --- |
| `ports.claude` | 专用 HTTP 监听的实际端口，样例为 `17897` |
| `nodes.claude` | 生效配置 `proxies` 中自己的具体 VPS 节点名，与 Clash 扩展中的 `claudeNode` 一致。启动器核对节点的 `server` 为 IP 地址 |
| `rendered_profile` | 当前核心实际加载的生成 YAML 在 WSL 可读的绝对路径。Verge 可从配置目录找到 `clash-verge.yaml`，用 `wslpath -u` 转换 Windows 路径 |
| `executables.claude` | 原生 ELF 或指向它的官方链接，常见为 `~/.local/bin/claude`。可用 `file -L ~/.local/bin/claude` 确认 |
| `controller` | Windows 例为 `{"windows_pipe":"verge-mihomo"}`，按实际管道名填写。Linux 可用 `{"unix_socket":"/absolute/path/to/controller.sock"}`，或带本机 `secret_file` 的回环 HTTP 控制器 |

在 Windows PowerShell 运行以下命令可以列出正在运行的 Verge 核心管道，将对应实例的名称填入 `windows_pipe`。一次实机检查发现，生成 YAML 中的管道值与运行实例名称不同；以后若预检在 Clash 重启后失败，可先核对这里。

~~~powershell
[IO.Directory]::GetFiles('\\.\pipe\') |
    ForEach-Object { ($_ -split '\\')[-1] } |
    Where-Object { $_ -match '^verge-mihomo($|-)' }
~~~

控制器启用了凭据时，将 `secret_file` 加在同一 `controller` 对象里，指向已有的 0600 本地文件。节点资料和控制器凭据只留在本机。用当前配置核对监听及实际握手后，再启用普通命令。

~~~bash
/usr/bin/python3 -I "$guard" check claude
/usr/bin/python3 -I "$guard" entries
export PATH="$HOME/.local/share/claude-native/bin:$PATH"
hash -r
type -t claude
type -P claude
claude-local --guard-check
claude --version
~~~

`guard.py entries` 生成 `claude` 与 `claude-local`。如果已有同名 shell 函数或别名，它的优先级高于 PATH。可以直接执行 `~/.local/share/claude-native/bin/claude --guard-check` 对照，确认后再把上面的 export 行加入个人 shell 配置。从旧双入口分发版迁移时，先用绝对路径验收新入口，再从个人 shell 配置中移除旧分发版的 PATH 行。如果厂商链接已由原有宿主维护器管理，继续沿用该部署，或将独立安装的 `executables.claude` 指向明确的官方 ELF。从业务目录运行 `claude` 即可沿用原有会话和项目。更新走官方 CLI 的原生更新流程。

## 本机环境与撤销

启动器只给本次进程树设置大小写 HTTP/HTTPS/ALL/WS 代理变量，回环放入 NO_PROXY。通过 WSLENV 将对应变量转发给新建的 Windows 子程序。已经运行的 GUI 或忽略代理的工具使用各自的网络路径。分发版沿用调用者的时区和语言。需要单次进程时区时可用 `TZ=Etc/UTC claude`，系统的 `/etc/localtime` 和 `/etc/timezone` 仍是 WSL 的文件。

撤销时移除个人 shell 配置中这一条原生 PATH 并新开终端。如果要移除安装的 Skill，在同版本检出中执行 `python3 -I claude-native/install.py --target claude --remove`。旧双入口部署和另一个分支使用自己的安装路径。

## 摘要和诊断范围

诊断读取`~/.claude/settings.json`，设置了 `CLAUDE_CONFIG_DIR` 时读取该目录的 `settings.json`。配置文件缺失、无法确认 `syncClaudeAiPlugins` 与 `syncClaudeAiSkills` 均为 `false`，或 `env` 中的已知隐私开关存在冲突时，诊断返回 1。该检查只报告用户级设置，未核对项目和组织策略。不会改写配置、登录、下载或修复 CLI。普通启动不要求先通过诊断。官方 `doctor` 子命令仍交给 Claude。

本地检查核对分发配置的基础字段、可执行文件和用户设置。只有显式实测才核对生成的代理配置、监听器和出口。原生版的 `--full` 与 `--live` 检查范围相同，隔离检查显示为不适用。诊断通过返回 0，有问题返回 1，参数错误返回 2。

Git 摘要从当前提交沿第一父提交回溯，重命名按删除和新增计算。日志统计匹配关键词的行数，不能据此确定构建结果。同一行可兼有警告和错误。会话摘要的 `ignored` 包含元数据和未支持的记录。超过 1 MiB 的行或格式损坏的记录计入 `skipped`，存在跳过行或整个会话无法识别时返回 1。统计量也可能暴露工作规模。若需要隐藏内容，请在原文进入对话前选用摘要。

## 可选命令检查

在启动器配置 `~/.config/claude-native/config.json` 顶层添加 `"command_guard": true`，与 `ports` 同级。下次用 `claude` 或 `claude-local` 启动时生效。移除该字段或设为 `false`，新会话即恢复默认行为。

启动器通过 `--settings` 为本次会话传入 `PreToolUse` 钩子，使用已配置的 Claude 监听端口。启用后，启动器会拒绝额外的 `--settings` 参数以防设置冲突。它不会改写用户的 `settings.json` 或自动配置 Codex。已有同类钩子时请先核对，避免重复执行或由其他钩子返回详细原因。

检查涵盖 Bash 和 PowerShell 中常见的清空、替换代理和指定直连的写法。对 `env` 或 `printenv` 输出用 `grep` 或 `rg` 匹配带行首锚点的代理键名时，支持只判断存在、只统计行数及指定的 `sed` 或 `cut` 脱敏写法。钩子拒绝时仅返回一句固定提示。要看最近一次记录，请在自己的 WSL 终端运行下列命令。

~~~bash
/usr/bin/python3 -I "$HOME/.claude/skills/claude-native/scripts/guard.py" last-denial
~~~

原生版在 `CLAUDE_CONFIG_DIR` 指定的目录记录，默认目录是 `~/.claude`。`.guard-last-denial` 只保存最近一次原因编号，权限为 `0600`。记录失败仍会拒绝命令，旧记录可能保留。同一用户权限下的进程可读取记录。不要把本机诊断输出自动附到对话中。

这是基于命令文本的辅助检查，依赖客户端执行钩子。模型生成的命令、其他钩子的输出和获准执行的命令输出仍可能进入会话。检查无法覆盖任意脚本或所有读取环境变量的方式，仍需保留原有权限限制和网络防护。
