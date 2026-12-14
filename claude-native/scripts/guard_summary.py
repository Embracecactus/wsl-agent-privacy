#!/usr/bin/python3 -I
"""Produce small, opt-in reports. Never copy free text into a report or an error."""
import json
import os
import re
import subprocess
import sys

MAX_LINE = 1 << 20
USAGE = ("在 WSL 用 claude --guard-summary 或 claude-local --guard-summary。\n"
         "可选用 git、log < build.log 或 history < session.jsonl。只输出统计。")
STAT = re.compile(rb" +(\d+) files? changed(?:, (\d+) insertions?\(\+\))?(?:, (\d+) deletions?\(-\))?")
LEVELS = {
    "error": re.compile(r"\b(?:errors?|fatal|failed|failure|exception|panic)\b|错误|失败".encode(), re.I),
    "warning": re.compile(r"\bwarn(?:ings?)?\b|警告".encode(), re.I),
}
TOOLS = {"Bash": "shell", "shell": "shell", "shell_command": "shell", "exec_command": "shell",
         "Read": "read", "Edit": "edit", "Write": "edit", "apply_patch": "edit",
         "Grep": "search", "Glob": "search"}


def git_summary():
    # First-parent positions preserve ordering without disclosing repository identifiers.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(LC_ALL="C", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
               GIT_ALLOW_PROTOCOL="", GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1")
    out = subprocess.run(
        ["/usr/bin/git", "--no-pager", "--no-replace-objects", "-c", "core.hooksPath=/dev/null",
         "-c", "core.fsmonitor=false", "log", "-5", "--first-parent", "--no-notes",
         "--format=format:commit", "--shortstat", "--no-show-signature", "--no-ext-diff",
         "--no-textconv", "--no-color", "--no-decorate", "--no-renames",
         "--diff-merges=first-parent", "--"],
        env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=5, check=True,
    ).stdout
    commits = []
    for line in out.splitlines():
        if line == b"commit" and len(commits) < 5:
            commits.append(dict(files=0, added=0, deleted=0))
        elif line:
            match = STAT.fullmatch(line)
            if not match or not commits or commits[-1]["files"]:
                raise ValueError
            commits[-1] = dict(zip(("files", "added", "deleted"), map(int, match.groups(b"0"))))
    if not commits:
        raise ValueError
    return {"commits": commits}


def count_tool(report, name):
    if not isinstance(name, str):
        raise ValueError
    key = "mcp" if name.startswith("mcp__") else TOOLS.get(name, "other")
    tools = report["tools"]
    tools[key] = tools.get(key, 0) + 1


def count_history(row, report):
    if not isinstance(row, dict):
        raise ValueError
    kind = row.get("type")
    if kind in ("user", "assistant"):
        message = row.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), (list, str)):
            raise ValueError
        blocks = message["content"]
        if isinstance(blocks, str):
            report[kind] += 1
            return
        if any(not isinstance(b, dict) or (b.get("type") == "tool_use"
               and not isinstance(b.get("name"), str)) for b in blocks):
            raise ValueError
        if any(b.get("type") == "text" for b in blocks):
            report[kind] += 1
        for block in blocks:
            if block.get("type") == "tool_use":
                count_tool(report, block["name"])
            elif block.get("type") == "tool_result":
                report["results"] += 1
        return
    if kind == "response_item":
        if not isinstance(row.get("payload"), dict):
            raise ValueError
        item = row["payload"]
        role = item.get("role")
        if item.get("type") == "message" and role in ("assistant", "user"):
            report[role] += 1
            return
        if item.get("type") in ("function_call", "custom_tool_call"):
            count_tool(report, item.get("name"))
            return
        if item.get("type") in ("function_call_output", "custom_tool_call_output"):
            report["results"] += 1
            return
    # Session metadata, reasoning and event mirrors do not contribute to message counts.
    if not isinstance(kind, str):
        raise ValueError
    report["ignored"] += 1


def stream_summary(kind, stream):
    report = dict(lines=0, skipped=0)
    if kind == "log":
        report.update(error=0, warning=0)
    else:
        report.update(user=0, assistant=0, tools={}, results=0, ignored=0)
    while line := stream.readline(MAX_LINE + 1):
        report["lines"] += 1
        if len(line) > MAX_LINE:
            while line and not line.endswith(b"\n"):
                line = stream.readline(MAX_LINE + 1)
            report["skipped"] += 1
        elif kind == "log":
            for level, pattern in LEVELS.items():
                if pattern.search(line):
                    report[level] += 1
        else:
            try:
                count_history(json.loads(line), report)
            except (ValueError, RecursionError):
                report["skipped"] += 1
    return report


def main(args):
    if args in ([], ["--help"], ["-h"]):
        print(USAGE)
        return 0
    if (args not in (["git"], ["log"], ["history"])
            or (args[0] != "git" and (sys.stdin is None or sys.stdin.isatty()))):
        print(USAGE, file=sys.stderr)
        return 2
    kind = args[0]
    try:
        data = git_summary() if kind == "git" else stream_summary(kind, sys.stdin.buffer)
        print(json.dumps({"kind": kind, **data}, sort_keys=True))
        if data.get("skipped") or (kind == "history" and data["ignored"] == data["lines"]):
            print("摘要不完整，请检查输入格式或超长行。", file=sys.stderr)
            return 1
        return 0
    except (OSError, ValueError, subprocess.SubprocessError):
        print("无法生成摘要，请检查当前仓库或输入。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
