# claude-bwrap 开发日志

## 2026-12-14 按需内容摘要与诊断

排障时可以用 `claude-bwrap --guard-summary` 只分享 Git 改动量、日志计数或指定会话的统计，避免附带原文。`claude-bwrap --doctor` 默认检查本机，显式加 `--live` 或 `--full` 才实测线路，也可加 `--json`。新开的隔离会话可以直接调用 `guard-summary`，`--doctor --full` 追加隔离自检。保留单独的 `claude-bwrap` 入口与私有 HOME。

本分支通过 17 项 Python 回归、DNS 样例和本机回环代理检查。在真实隔离空间内运行了合成日志摘要。两种安装顺序均验证了入口、重复安装、摘要、诊断与移除。线路测试使用模拟响应，未调用模型。23 个文件的 ZIP 重复构建结果一致，本次 SHA-256 为 `bcd532964b25c4bf6f9f17a9f0349941db1f332e1dd53a4e74de891ee009a869`。

从本分支用 `git log -1 --format=%H --grep="^Add opt-in content summaries and diagnostics to claude-bwrap$"` 查到本次提交，前一版为 `f5842339930b`。[使用说明](README.md#按需摘要与诊断) · [复验](checks/README.md#摘要与诊断回归)

| 日期 | 变更 | 可追溯记录 |
| --- | --- | --- |
| 2026-11-16 至 11-17 | 开始在 WSL 使用独立网络空间与宿主代理中继，逐项核对直连、DNS 和进程清理。 | [完整项目时间线](https://github.com/Embracecactus/wsl-agent-privacy/blob/main/CHANGELOG.md) |
| 2026-11-18 | 首个可检出的隔离分发版，包含私有 HOME、固定监听复核、时区检查和受管 CLI 更新。 | [原始提交 fa3f00a](https://github.com/Embracecactus/wsl-agent-privacy/commit/fa3f00a216e390dc9b6f068d979590875b72f3af) · [当时的验收](PROTECTION.md) |
| 2026-11-23 | 从以上隔离分发快照建立长期分支。Skill、安装包及 PATH 目录改名为 `claude-bwrap`。它只注册同名命令，继续复用原隔离版配置与私有 HOME。 | [安装与共存](claude-bwrap/references/setup.md) · [复验](checks/README.md) |

两个分支可独立更新。历史标签 `claude-bwrap-2026-11-18` 固定原始隔离分发提交，`claude-native-2026-11-23` 固定拆分前的双入口快照。[历史标签](https://github.com/Embracecactus/wsl-agent-privacy/tags)
