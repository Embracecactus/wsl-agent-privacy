"""Opt-in Claude diagnostics. Never print raw configuration or child output."""
import json
from pathlib import Path
import subprocess
import sys

import route


# These are comparison values, not overrides. A report never changes a setting.
CLAUDE_TELEMETRY_OPT_OUT = {
    "DISABLE_TELEMETRY": "1",
    "DISABLE_ERROR_REPORTING": "1",
    "DISABLE_FEEDBACK_COMMAND": "1",
    "CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY": "1",
    "CLAUDE_CODE_DISABLE_FEATURE_FLAGS": "1",
    "DISABLE_GROWTHBOOK": "1",
    "DO_NOT_TRACK": "1",
    "CLAUDE_CODE_ENABLE_TELEMETRY": "0",
    "OTEL_LOG_USER_PROMPTS": "0",
    "OTEL_LOG_SYSTEM_PROMPTS": "0",
    "CLAUDE_CODE_SYNC_SKILLS": "0",
}

SYNC_OFF = {"syncClaudeAiPlugins": False, "syncClaudeAiSkills": False}


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def privacy_state(settings):
    try:
        if not settings.is_file() or settings.stat().st_size > 4 * 1024 * 1024:
            raise ValueError
        config = json.loads(settings.read_bytes(), object_pairs_hook=unique_fields)
        if not isinstance(config, dict):
            raise ValueError
        sync_off = all(config.get(key) is value for key, value in SYNC_OFF.items())
        env = config.get("env", {})
        conflict = not isinstance(env, dict) or any(
            key in env and str(env[key]).lower() not in (value, "true" if value == "1" else "false")
            for key, value in CLAUDE_TELEMETRY_OPT_OUT.items()
        )
    except (OSError, ValueError, RecursionError):
        return {"sync": "unknown", "privacy_env": "unknown"}
    return {"sync": "off" if sync_off else "not_confirmed",
            "privacy_env": "conflict" if conflict else "no_conflict"}


def main(args, *, settings, load_config, check_binary, check_bwrap):
    command = "claude-bwrap"
    options = set(args)
    if (len(options) != len(args) or options - {"--live", "--full", "--json"}
            or {"--live", "--full"} <= options):
        print(f"用法：{command} --doctor [--live | --full] [--json]", file=sys.stderr)
        return 2
    scope = "full" if "--full" in options else "live" if "--live" in options else "local"
    report = dict(scope=scope, mode="bwrap",
                  route="not_checked", program="not_checked",
                  isolation="not_checked",
                  **privacy_state(settings))
    actions = []
    if report["sync"] != "off" or report["privacy_env"] != "no_conflict":
        actions.append("核对 settings.json 中的 env，并确认 syncClaudeAiPlugins 和 syncClaudeAiSkills 均为 false")
    try:
        cfg = load_config()
        route.safe_port(cfg["ports"]["claude"])
        route.safe_node(cfg["nodes"]["claude"])
        if not isinstance(cfg["controller"], dict) or not cfg["controller"]:
            raise ValueError
        if not Path(cfg["rendered_profile"]).expanduser().is_absolute():
            raise ValueError
        report["route_config"] = "ok"
    except (OSError, KeyError, TypeError, ValueError, RuntimeError):
        report["route_config"] = "invalid"
        actions.append("核对分发版 config.json 的权限、端口、节点、控制器和配置路径")
    if report["route_config"] == "ok":
        try:
            check_binary(cfg)
            report["program"] = "ok"
        except FileNotFoundError:
            report["program"] = "missing"
            actions.append("找不到 Claude 程序，请核对 executables.claude 并按安装说明手动恢复")
        except (OSError, KeyError, TypeError, ValueError, RuntimeError):
            report["program"] = "invalid"
            actions.append("核对 executables.claude 指向的 Linux 可执行文件和权限")
    try:
        check_bwrap()
        report["bwrap"] = "ok"
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        report["bwrap"] = "invalid"
        actions.append("核对 bubblewrap 版本、属主和权限")
    if scope != "local" and report["route_config"] == "ok":
        try:
            route.check(cfg, "claude")
            report["route"] = "ok"
        except (OSError, RuntimeError):
            report["route"] = "failed"
            actions.append("核对专用监听和节点后重试线路检查")
    if scope == "full" and not actions:
        try:
            check_isolation()
            report["isolation"] = "ok"
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            report["isolation"] = "failed"
            actions.append("请运行 claude-bwrap --self-test 定位隔离问题")
    report.update(ok=not actions, actions=actions)
    if "--json" in options:
        print(json.dumps(report, sort_keys=True, ensure_ascii=False))
    else:
        print(command + " · bwrap 隔离" + (" · 需处理" if actions else " · 检查通过"))
        print("插件和技能同步" + ("已关闭" if report["sync"] == "off" else "未确认关闭") +
              " · 隐私环境变量" + ("无已知冲突" if report["privacy_env"] == "no_conflict" else "需核对"))
        labels = {"not_checked": "未检查", "ok": "通过", "failed": "失败", "not_applicable": "不适用"}
        print("专用出口" + labels[report["route"]] + " · 隔离自检" + labels[report["isolation"]])
        if scope == "local":
            print(f"运行 {command} --doctor --live 实测线路，运行 {command} --guard-summary 查看摘要用法")
        for action in actions:
            print("• " + action)
    return int(bool(actions))


def check_isolation():
    proc = subprocess.run(
        ["/usr/bin/python3", "-I", str(Path(__file__).with_name("guard.py")), "run", "claude", "--self-test"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=120,
        check=True,
    )
    checks = json.loads(proc.stdout)
    if not isinstance(checks, dict) or checks.get("proxy_tls") != "verified" or checks.get("summary") != "ok":
        raise ValueError
