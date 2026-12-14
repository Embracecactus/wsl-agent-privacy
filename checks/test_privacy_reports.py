"""Synthetic inputs only, including error paths and the launcher command boundary."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parents[1] / "claude-bwrap/scripts"
sys.path.insert(0, str(HERE))
import doctor
import guard
import guard_summary as summary

MARK = "PRIVATE_FIXTURE_zz99"


class SummaryTests(unittest.TestCase):
    def invoke(self, *args, data=b"", cwd=None, expected=0):
        proc = subprocess.run(["/usr/bin/python3", "-IB", str(HERE / "guard_summary.py"), *args],
                              cwd=cwd, input=data, capture_output=True, timeout=10)
        self.assertNotIn(MARK.encode(), proc.stdout + proc.stderr)
        self.assertNotIn(b"Traceback", proc.stderr)
        self.assertEqual(proc.returncode, expected, proc.stderr)
        if expected == 0:
            self.assertFalse(proc.stderr)
        return json.loads(proc.stdout) if proc.stdout else None

    def test_git_counts_only_local_commits(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / MARK
            root.mkdir()

            def git(*args):
                subprocess.run(["/usr/bin/git", "-c", "user.name=" + MARK,
                                "-c", "user.email=" + MARK + "@example.invalid",
                                "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                                *args], cwd=root, check=True, capture_output=True,
                               env={"HOME": folder, "GIT_CONFIG_NOSYSTEM": "1", "PATH": "/usr/bin"})

            git("init", "--template=")
            self.assertIsNone(self.invoke("git", expected=1, cwd=root))
            for n in range(6):
                (root / MARK).write_text((MARK + "\n") * (n + 1))
                git("add", MARK)
                git("commit", "-m", MARK)
            git("commit", "--allow-empty", "-m", MARK)
            before = (root / ".git/index").read_bytes()
            with mock.patch.dict(os.environ, GIT_DIR=MARK, GIT_TRACE="1"):
                data = self.invoke("git", cwd=root)
            self.assertEqual(data, dict(kind="git", commits=[dict(files=0, added=0, deleted=0)]
                                       + [dict(files=1, added=1, deleted=0)] * 4))
            self.assertEqual(before, (root / ".git/index").read_bytes())

    def test_git_rejects_unexpected_output(self):
        with mock.patch.object(subprocess, "run", return_value=mock.Mock(stdout=b"commit\n" + MARK.encode())):
            with self.assertRaises(ValueError):
                summary.git_summary()

    def test_logs_have_fixed_fields_and_count_lines(self):
        data = (f"ERROR: {MARK} /home/{MARK} error\nWARNING https://{MARK}\n失败\nother\n").encode()
        self.assertEqual(self.invoke("log", data=data), dict(kind="log", lines=4, skipped=0, error=2, warning=1))

    def test_history_omits_names_arguments_messages_and_dynamic_keys(self):
        rows = [
            dict(type="user", message=dict(content=MARK)),
            dict(type="assistant", message=dict(content=[dict(type="text", text=MARK),
                 dict(type="tool_use", name="Bash", input=MARK),
                 dict(type="tool_use", name="mcp__" + MARK), dict(type="tool_use", name=MARK)])),
            dict(type="user", message=dict(content=[dict(type="tool_result", content=MARK)])),
            dict(type="response_item", payload=dict(type="message", role="user", content=MARK)),
            dict(type="response_item", payload=dict(type="function_call", name="exec_command", arguments=MARK)),
            dict(type="response_item", payload=dict(type="custom_tool_call", name="apply_patch", input=MARK)),
            dict(type="response_item", payload=dict(type="function_call_output", output=MARK)),
            dict(type="event_msg", payload=MARK),
        ]
        data = b"".join(json.dumps(row).encode() + b"\n" for row in rows)
        self.assertEqual(self.invoke("history", data=data), dict(kind="history", lines=8, skipped=0,
                         user=2, assistant=1, results=2, ignored=1, tools=dict(shell=2, edit=1, mcp=1, other=1)))

    def test_oversized_and_broken_records_are_visible(self):
        big = MARK.encode() + b"x" * (2 * summary.MAX_LINE) + b"\n"
        self.assertEqual(self.invoke("log", data=big + b"fatal", expected=1),
                         dict(kind="log", lines=2, error=1, warning=0, skipped=1))
        data = big + MARK.encode() + b"\n\xff\n" + b"[" * 4000 + b'\n{"type":[]}\nnull\n'
        report = self.invoke("history", data=data, expected=1)
        self.assertEqual(report["skipped"], 6)
        self.assertEqual(report["lines"], 6)
        self.assertEqual(self.invoke("history", data=b'{"type":"event_msg"}', expected=1)["ignored"], 1)

    def test_reject_paths_and_extra_arguments(self):
        self.assertIsNone(self.invoke("log", MARK, expected=2))
        self.assertIsNone(self.invoke(MARK, expected=2))

    def test_summary_help_and_interactive_input_do_not_wait(self):
        with mock.patch.object(sys, "stdin") as stdin, contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            stdin.isatty.return_value = True
            self.assertEqual(summary.main([]), 0)
            self.assertIn("guard-summary", output.getvalue())
            self.assertEqual(summary.main(["history"]), 2)
            stdin.buffer.readline.assert_not_called()


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        enter = self.stack.enter_context
        self.home = Path(enter(tempfile.TemporaryDirectory()))
        self.cfg = dict(ports={"claude": 17897, "codex": 17898}, nodes={"claude": MARK},
                        executables={"claude": "/usr/bin/true"}, rendered_profile="/" + MARK,
                        controller={"windows_pipe": MARK})
        self.route = enter(mock.patch.object(guard.route, "check", side_effect=AssertionError("network")))
        enter(mock.patch.object(guard, "load_config", return_value=self.cfg))
        enter(mock.patch.object(os, "execve", side_effect=AssertionError("unexpected launch")))
        enter(mock.patch.object(guard, "STATE_DIR", self.home / "state"))
        guard.private_dir(guard.private_dir(guard.STATE_DIR) / "claude")
        enter(mock.patch.object(guard, "check_bubblewrap"))
        self.settings = guard.STATE_DIR / "claude/.claude/settings.json"
        self.settings.parent.mkdir(parents=True)
        self.settings.write_text(json.dumps({**doctor.SYNC_OFF, "other": MARK}))

    def invoke(self, *args, expected=0):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = guard.run_tool("claude", list(args))
        self.assertEqual(code, expected)
        self.assertNotIn(MARK, out.getvalue() + err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())
        if "--json" in args and out.getvalue():
            return json.loads(out.getvalue())
        return out.getvalue()

    def test_offline_and_settings_unchanged(self):
        before = self.settings.read_bytes()
        result = self.invoke("--doctor", "--json")
        self.assertEqual(result["mode"], "bwrap")
        self.assertEqual(result["route"], "not_checked")
        self.assertEqual(result["sync"], "off")
        self.assertEqual(result["program"], "ok")
        self.assertIn("未检查", self.invoke("--doctor"))
        self.assertEqual(self.settings.read_bytes(), before)
        self.route.assert_not_called()

    def test_bad_settings_and_conflicts_are_redacted(self):
        self.settings.write_text(json.dumps({**doctor.SYNC_OFF, "env": {"OTEL_LOG_USER_PROMPTS": MARK}}))
        self.assertEqual(self.invoke("--doctor", "--json", expected=1)["privacy_env"], "conflict")
        self.settings.write_text('{"syncClaudeAiSkills":true,"syncClaudeAiSkills":false}')
        self.assertEqual(self.invoke("--doctor", "--json", expected=1)["sync"], "unknown")
        self.settings.write_text('{"syncClaudeAiSkills":false}')
        self.assertEqual(self.invoke("--doctor", "--json", expected=1)["sync"], "not_confirmed")

    def test_no_download_and_no_live_check_on_invalid_config(self):
        missing = self.home / MARK
        self.cfg["executables"]["claude"] = str(missing)
        self.assertEqual(self.invoke("--doctor", "--json", expected=1)["program"], "missing")
        self.assertFalse(missing.exists())
        self.cfg["ports"]["claude"] = MARK
        self.assertEqual(self.invoke("--doctor", "--live", "--json", expected=1)["route"], "not_checked")

    def test_live_only_when_requested(self):
        self.route.side_effect = RuntimeError(MARK)
        self.assertEqual(self.invoke("--doctor", "--full", "--json", expected=1)["route"], "failed")
        self.route.side_effect = None
        self.assertEqual(self.invoke("--doctor", "--live", "--json")["route"], "ok")
        self.route.assert_called_with(self.cfg, "claude")

    def test_unknown_arguments_do_not_reach_cli(self):
        self.invoke("--doctor", "--full", "--live", expected=2)
        self.invoke("--doctor", MARK, expected=2)
        self.invoke("--guard-summary", "history", MARK, expected=2)
        with mock.patch.object(guard, "load_config", side_effect=AssertionError):
            self.assertIn("guard-summary", self.invoke("--guard-summary"))

    def test_full_verifies_probe_before_claiming_success(self):
        self.route.side_effect = None
        data = dict(summary="ok", proxy_tls="verified", private=MARK)
        child = mock.Mock(stdout=json.dumps(data).encode())
        with mock.patch.object(subprocess, "run", return_value=child) as execute:
            self.assertEqual(self.invoke("--doctor", "--full", "--json")["isolation"], "ok")
            self.assertEqual(execute.call_args.args[0][-3:], ["run", "claude", "--self-test"])
            self.assertEqual(execute.call_args.kwargs["stderr"], subprocess.DEVNULL)
            child.stdout = MARK.encode()
            self.assertEqual(self.invoke("--doctor", "--full", "--json", expected=1)["isolation"], "failed")

    def test_summary_runs_inside_namespace(self):
        import socket
        previous = Path.cwd()
        self.stack.callback(os.chdir, previous)
        os.chdir(self.home)
        self.stack.enter_context(mock.patch.object(guard, "HOME_DIR", self.home))
        runtime = self.home / "runtime"
        runtime.mkdir()
        relay = runtime / "relay.sock"
        server = self.stack.enter_context(socket.socket(socket.AF_UNIX))
        server.bind(str(relay))
        native = Path("/usr/bin/true")
        cmd, env, _ = guard.prepare_namespace(self.cfg, "claude", [], runtime, relay, native, native, False)
        # Run the helper in place of the synthetic CLI, retaining the real sandbox entry.
        cmd[cmd.index("--settings") - 1:] = ["guard-summary", "log"]
        proc = subprocess.run(cmd, env=env, input=b"ERROR " + MARK.encode(), capture_output=True, timeout=12)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertFalse(proc.stderr)
        self.assertEqual(json.loads(proc.stdout), dict(kind="log", error=1, warning=0, lines=1, skipped=0))


if __name__ == "__main__":
    unittest.main()
