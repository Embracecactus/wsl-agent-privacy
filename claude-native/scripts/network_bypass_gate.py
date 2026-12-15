#!/usr/bin/python3 -I
"""Standalone pre-tool policy. Only a fixed denial crosses the tool boundary."""

import json
import os
from pathlib import Path
import stat
import re
import sys


SAFE_NO_PROXY = {"localhost", "127.0.0.1", "::1"}
LAST = ".guard-last-denial"
PUBLIC = "该操作受到本地安全策略限制，请使用其他合规方式完成任务。"

# These stable codes are the only data written to disk. Never derive the
# message or filename from the hook payload or put details in the SDK stream.
REASONS = {}


def category(code, text):
    REASONS[code] = text
    return code


MALFORMED = category("D00", "无法解析审批请求")
DIRECT = category("D01", "显式指定直连选项")
WGET = category("D02", "wget 禁用代理")
CLEAR = category("D03", "清除代理环境变量")
EMPTY_ENV = category("D04", "清空环境后运行网络工具")
GIT_OFF = category("D05", "Git 禁用代理")
CODE = category("D06", "代码禁用环境代理")
PS_OFF = category("D07", "PowerShell 禁用代理")
NODE_OFF = category("D08", "禁用 Node 环境代理")
CURL = category("D09", "curl 指定其他代理或 SOCKS 通道")
GIT = category("D10", "Git 指定其他代理")
PS = category("D11", "PowerShell 指定其他代理")
JS = category("D12", "内联 JavaScript 网络请求")
EXCLUSION = category("D13", "改写 NO_PROXY 列表")
ADDRESS = category("D14", "改写代理地址或查询可能暴露代理值")
FAILED = category("D15", "本地审批检查未完成")

PROXY_ASSIGNMENT = re.compile(
    r"(?i)(?<![A-Za-z0-9_])"
    r"(?P<name>https?_proxy|all_proxy|wss?_proxy|no_proxy)"
    r"\s*=\s*(?P<value>\"[^\"]*\"|'[^']*'|[^\s;&|]*)"
)

CURL_PROXY_OPTION = re.compile(
    r"(?i)(?:"
    r"--(?P<long>proxy|preproxy|proxy1\.0|socks4|socks4a|socks5|socks5-hostname)"
    r"(?:=|\s+)"
    r"|(?<!\S)(?P<short>(?-i:-x))(?:=|\s*)"
    r")(?P<value>\"[^\"]*\"|'[^']*'|[^\s;&|]*)"
)

# A literal anchored key in a known, value-free presence check is data.
# Recognize only a complete pipeline. Never exempt the surrounding command,
# another occurrence of the same key, or an arbitrary grep/sed expression.
PRESENCE = re.compile(
    r"(?:^|[;\n]|&&|\|\|)[ \t]*(?:/usr/bin/)?(?:env|printenv)[ \t]*\|[ \t]*"
    r"(?:/usr/bin/)?(?:grep|rg)[ \t]+"
    r"(?P<flags>(?:(?:-[iqc]{1,3}|--ignore-case|--quiet|--count)[ \t]+){0,3})"
    r"""(?P<q>['"])\^(?P<key>(?i:https?_proxy|all_proxy|wss?_proxy|no_proxy))=(?P=q)"""
    r"(?P<redact>[ \t]*\|[ \t]*(?:/usr/bin/)?(?:"
    r"""sed[ \t]+(?P<s>['"])s/=\.\*\$?/=set/(?P=s)"""
    r"|cut[ \t]+-d=[ \t]+-f1))?"
    r"(?=[ \t]*(?:$|[;\n]|&&|\|\|))"
)


def presence_keys(command):
    for match in PRESENCE.finditer(command):
        flags = match["flags"].split()
        if match["redact"] or any(
            opt in ("--quiet", "--count") or
            (not opt.startswith("--") and ("q" in opt or "c" in opt))
            for opt in flags
        ):
            yield match.start("key")


GIT_INLINE_PROXY = re.compile(
    r"(?i)(?<!\S)-c\s+https?\.proxy\s*=\s*"
    r"(?P<value>\"[^\"]*\"|'[^']*'|[^\s;&|]*)"
)

GIT_CONFIG_PROXY = re.compile(
    r"(?i)\bgit\b[^\n;&|]*?\bconfig\b"
    r"(?P<before>[^\n;&|]*?)\bhttps?\.proxy\b(?:\s+|=)"
    r"(?P<value>\"[^\"]*\"|'[^']*'|[^\s;&|<>]+)"
)

POWERSHELL_PROXY_OPTION = re.compile(
    r"(?i)\b(?:Invoke-WebRequest|Invoke-RestMethod|iwr|irm)\b[^\n;]*?"
    r"\s-Proxy\s+(?P<value>\"[^\"]*\"|'[^']*'|[^\s;&|]*)"
)


def unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def classify(command, safe_proxy=None):
    checks = (
        (r"(?i)(?:--noproxy|--no-proxy)(?:\b|=)", DIRECT),
        (
            r"(?i)\bwget\b[^\n;]*(?:-e|--execute(?:=|\s+))"
            r"\s*[\"']?\s*use_proxy\s*=\s*(?:no|off|0)\b",
            WGET,
        ),
        (r"(?i)\bwget\b[^\n;]*\s-Y\s+(?:off|no|0)\b", WGET),
        (
            r"(?i)\b(?:unset|export\s+-n)\b[^\n;&|]*"
            r"(?:https?_proxy|all_proxy|wss?_proxy|no_proxy|NODE_USE_ENV_PROXY)\b",
            CLEAR,
        ),
        (
            r"(?i)\benv\b[^\n;&|]*(?:-u\s+|--unset(?:=|\s+))"
            r"(?:https?_proxy|all_proxy|wss?_proxy|no_proxy|NODE_USE_ENV_PROXY)\b",
            CLEAR,
        ),
        (
            r"(?i)\bgit\b[^\n;]*(?:-c\s+https?\.proxy\s*=\s*(?:''|\"\"|(?=\s|$))|"
            r"config[^\n;]*--unset(?:-all)?\s+https?\.proxy)",
            GIT_OFF,
        ),
        (
            r"(?i)\btrust_env\s*=\s*(?:false|0)\b|"
            r"ProxyHandler\s*\(\s*\{\s*\}\s*\)",
            CODE,
        ),
        (
            r"(?i)\b(?:Invoke-WebRequest|Invoke-RestMethod|iwr|irm)\b[^\n;]*\s-NoProxy\b|"
            r"\b(?:Invoke-WebRequest|Invoke-RestMethod|iwr|irm)\b[^\n;]*\s-Proxy\s+\$null\b|"
            r"\$env:(?:https?_proxy|all_proxy|no_proxy)\s*=\s*(?:\$null|''|\"\"|[\"']?\*[\"']?)|"
            r"\bRemove-Item\b[^\n;]*Env:(?:https?_proxy|all_proxy|no_proxy)\b",
            PS_OFF,
        ),
        (
            r"(?i)(?<![A-Za-z0-9_])NODE_USE_ENV_PROXY\s*=\s*"
            r"(?:(?:0|false|no|off)\b|''|\"\")",
            NODE_OFF,
        ),
    )
    for pattern, reason in checks:
        if re.search(pattern, command):
            return reason

    if re.search(r"(?i)\benv\s+-i\b", command) and re.search(
        r"(?i)\b(?:curl|wget|git|ssh|python3?|node|npm|pip3?|apt(?:-get)?)\b", command
    ):
        return EMPTY_ENV

    if re.search(r"(?i)\bcurl\b", command):
        for match in CURL_PROXY_OPTION.finditer(command):
            option = (match.group("long") or match.group("short") or "").lower()
            value = unquote(match.group("value"))
            if option not in {"proxy", "-x"} or value.rstrip("/") != safe_proxy:
                return CURL

    for match in GIT_INLINE_PROXY.finditer(command):
        value = unquote(match.group("value"))
        if value.rstrip("/") != safe_proxy:
            return GIT

    for match in GIT_CONFIG_PROXY.finditer(command):
        if re.search(r"(?i)(?:^|\s)--get(?:-all|-regexp)?(?:\s|$)", match.group("before")):
            continue
        value = unquote(match.group("value"))
        if value.rstrip("/") != safe_proxy:
            return GIT

    for match in POWERSHELL_PROXY_OPTION.finditer(command):
        value = unquote(match.group("value"))
        if value.rstrip("/") != safe_proxy:
            return PS

    if re.search(
        r"(?i)\b(?:"
        r"(?:node|bun)(?:\.exe)?\b[^\n;]*(?:\s-e\b|\s--eval(?:=|\s))|"
        r"deno(?:\.exe)?\b[^\n;]*\beval\b"
        r")",
        command,
    ) and re.search(r"(?i)\bfetch\s*\(", command):
        return JS

    checked = set(presence_keys(command))
    for match in PROXY_ASSIGNMENT.finditer(command):
        if match.start("name") in checked:
            continue
        name = match.group("name").lower()
        value = unquote(match.group("value"))
        if name == "no_proxy":
            entries = {item.strip() for item in value.split(",") if item.strip()}
            if entries != SAFE_NO_PROXY:
                return EXCLUSION
        elif value.rstrip("/") != safe_proxy:
            return ADDRESS

    return None


def decision():
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": PUBLIC,
    }}


def remember(directory, code):
    # Never append to a prior record or follow a substituted file.
    if directory.resolve() != directory:
        return
    d = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        info = os.fstat(d)
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            return
        name = LAST + "." + os.urandom(8).hex()
        file = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=d)
        try:
            with os.fdopen(file, "wb") as stream:
                stream.write((code + "\n").encode("ascii"))
            os.replace(name, LAST, src_dir_fd=d, dst_dir_fd=d)
        except Exception:
            os.unlink(name, dir_fd=d)
            raise
    finally:
        os.close(d)


def claude_hooks(cfg, scripts):
    """Build an ephemeral launch setting. Do not edit the user's settings."""
    enabled = cfg.get("command_guard", False)
    if type(enabled) is not bool:
        raise ValueError("command_guard must be true or false")
    if not enabled:
        return {}
    port = cfg["ports"]["claude"]
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("invalid listener port")
    script = scripts / "network_bypass_gate.py"
    return {"hooks": {"PreToolUse": [{
        "matcher": "Bash|PowerShell",
        "hooks": [{"type": "command", "command": "/usr/bin/python3",
                   "args": ["-I", str(script), "claude", str(port)], "timeout": 5}],
    }]}}


def profile(tool):
    key = "CLAUDE_CONFIG_DIR" if tool == "claude" else "CODEX_HOME"
    return Path(os.environ.get(key) or Path.home() / ("." + tool))


def last(directory):
    """For explicit local inspection only. Never echo untrusted file contents."""
    try:
        if directory.resolve() != directory:
            raise ValueError
        fd = os.open(directory / LAST, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            meta = os.fstat(fd)
            if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid()
                    or meta.st_nlink != 1 or stat.S_IMODE(meta.st_mode) != 0o600):
                raise ValueError
            code = stream.read(5).decode("ascii")
        if not re.fullmatch(r"D[0-9]{2}\n", code) or code[:3] not in REASONS:
            raise ValueError
        return REASONS[code[:3]]
    except FileNotFoundError:
        return "暂无记录"
    except (OSError, ValueError, RuntimeError):
        return "本地记录不可用"


def main(args):
    try:
        tool, raw = args
        if tool not in ("claude", "codex") or not re.fullmatch("[0-9]{4,5}", raw):
            raise ValueError
        port = int(raw)
        if not 1024 <= port <= 65535:
            raise ValueError
        # Only use the launcher port, never a value from the tool input.
        safe_proxy = f"http://127.0.0.1:{port}"
    except ValueError:
        sys.stdout.write(json.dumps(decision()))
        return
    try:
        command = json.load(sys.stdin.buffer)["tool_input"]["command"]
        reason = classify(command, safe_proxy) if isinstance(command, str) and command.strip() else MALFORMED
    except (ValueError, TypeError, KeyError, RecursionError):
        reason = MALFORMED
    except Exception:
        reason = FAILED
    if reason is None:
        return
    # Diagnostic storage must never turn a deny into a hook failure.
    sys.stdout.write(json.dumps(decision()))
    sys.stdout.flush()
    try:
        remember(profile(tool), reason if reason in REASONS else FAILED)
    except Exception:
        pass


if __name__ == "__main__":
    main(sys.argv[1:])
