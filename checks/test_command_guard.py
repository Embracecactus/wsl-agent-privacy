"""Inputs below are text fixtures. No fixture is executed as a shell command."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "claude-bwrap/scripts"
sys.path.insert(0, str(SCRIPTS))
import guard
import network_bypass_gate as gate


EXAMPLE = ("df -h . | tail -1; mkdir -p ~/example && ls -la ~/example; "
           "env | grep -i '^https_proxy=' | sed 's/=.*/=set/'")
METHOD = "curl -X GET https://example.invalid"
READS = (
    EXAMPLE, METHOD, "curl -XPOST https://example.invalid",
    "printenv | grep -i '^HTTP_PROXY=' | cut -d= -f1",
    'env | rg -i "^ALL_PROXY=" | sed "s/=.*/=set/"',
    "/usr/bin/env | /usr/bin/grep -iq '^no_proxy='",
    "env | grep -c '^WSS_PROXY='", "env | grep --quiet '^ws_proxy='",
    "env | grep -i '^https_proxy=' | sed 's/=.*$/=set/' && ls",
    "git config --get http.proxy", "printf 'ok'", "df -h ~",
)
DENIED = (
    "export HTTPS_PROXY=http://bad.invalid", "env http_proxy= tool",
    "ALL_PROXY=other", "WS_PROXY=other", "wss_proxy=other", "NO_PROXY=*",
    "unset https_proxy", "export -n ALL_PROXY", "env -u NO_PROXY curl URL",
    "env -i python3", "curl --noproxy '*'", "wget --no-proxy",
    "curl -X POST -x other URL", "curl -xother URL", "curl --proxy=other",
    "curl --socks5 other URL", "wget -Y off", "wget -e use_proxy=no",
    "git -c http.proxy=other fetch", "git config --global https.proxy other",
    "git config --unset http.proxy", "Invoke-WebRequest -Proxy other",
    "Invoke-RestMethod -NoProxy", "Remove-Item Env:ALL_PROXY",
    "$env:HTTPS_PROXY = $null", "NODE_USE_ENV_PROXY=0 node app",
    "python -c 'client.trust_env=False'", "node -e 'fetch(url)'",
    "env | grep -i '^https_proxy='", "env | grep -i '^https_proxy=' | cat",
    "env | grep -i '^https_proxy=' | sed 's/nothing/=set/'",
    "env | grep -i '^https_proxy=' | tee log | sed 's/=.*/=set/'",
    "grep '^https_proxy=' data", "echo 'https_proxy=not-a-check'",
)


class GateTests(unittest.TestCase):
    def test_presence_checks_and_regular_commands(self):
        for cmd in READS:
            with self.subTest(cmd=cmd):
                self.assertIsNone(gate.classify(cmd))

    def test_denials_including_mixed_commands(self):
        for cmd in DENIED:
            for mixed in (cmd, EXAMPLE + "; " + cmd, cmd + " && " + EXAMPLE):
                with self.subTest(cmd=mixed):
                    self.assertIn(gate.classify(mixed), gate.REASONS)

    def test_safe_values_are_still_per_installation(self):
        pinned = 'http://127.0.0.1:12345'
        for cmd in ('HTTPS_PROXY=http://127.0.0.1:12345/',
                    'curl -x http://127.0.0.1:12345 site',
                    'NO_PROXY=localhost,127.0.0.1,::1'):
            self.assertIsNone(gate.classify(cmd, pinned))
        self.assertTrue(gate.classify('HTTPS_PROXY=http://127.0.0.1:12346', pinned))

    def test_local_report_never_echoes_untrusted_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.assertEqual(gate.last(home), '暂无记录')
            marker = home / gate.LAST
            marker.write_bytes(b'D00\n')
            marker.chmod(0o600)
            self.assertEqual(gate.last(home), gate.REASONS[gate.MALFORMED])
            for data in (b'D99\n', b'PRIVATE', b'\xff'):
                marker.write_bytes(data)
                self.assertEqual(gate.last(home), "本地记录不可用")
            marker.unlink()
            marker.symlink_to(home / 'not-here')
            self.assertEqual(gate.last(home), "本地记录不可用")

    def test_config_and_hook_arguments(self):
        self.assertEqual(gate.claude_hooks({}, SCRIPTS), {})
        self.assertEqual(gate.claude_hooks({"command_guard": False}, SCRIPTS), {})
        for flag in (None, 1, "false"):
            with self.assertRaises(ValueError):
                gate.claude_hooks({"command_guard": flag}, SCRIPTS)
        for bad in (None, False, 80, 65536, "12345"):
            with self.assertRaises(ValueError):
                gate.claude_hooks({"command_guard": True, "ports": {"claude": bad}}, SCRIPTS)
        cfg = {"command_guard": True, "ports": {"claude": 12345}}
        group, = gate.claude_hooks(cfg, SCRIPTS)["hooks"]["PreToolUse"]
        self.assertEqual(group["matcher"], "Bash|PowerShell")
        hook, = group["hooks"]
        run = [hook["command"], *hook["args"]]
        with tempfile.TemporaryDirectory() as tmp:
            for port in ("12345", "12346"):
                cmd = "curl -x http://127.0.0.1:" + port + " site"
                event = json.dumps({"tool_input": {"command": cmd}}).encode()
                proc = subprocess.run(run, input=event, capture_output=True, check=True, env={"HOME": tmp})
                self.assertFalse(proc.stderr)
                if port == "12345":
                    self.assertFalse(proc.stdout)
                else:
                    self.assertEqual(json.loads(proc.stdout), gate.decision())
            for args in ([], ["claude", "bad"], ["other", "12345"]):
                proc = subprocess.run(run[:3] + args, input=b"{}", capture_output=True,
                                      check=True, env={"HOME": tmp})
                self.assertFalse(proc.stderr)
                self.assertEqual(json.loads(proc.stdout), gate.decision())

    def test_every_deny_has_the_same_public_response(self):
        for cmd in DENIED:
            with self.subTest(cmd=cmd):
                event = json.dumps({'tool_input': {'command': cmd}}).encode()
                response = self.run_hook(event)
                self.assertEqual(response.stderr, b'')
                self.assertEqual(json.loads(response.stdout), {'hookSpecificOutput': {
                    'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                    'permissionDecisionReason': '该操作受到本地安全策略限制，请使用其他合规方式完成任务。'}})

    def run_hook(self, data, home=None, tool="claude"):
        with tempfile.TemporaryDirectory() as tmp:
            return subprocess.run(["/usr/bin/python3", "-I", gate.__file__, tool, "12345"],
                                  input=data, timeout=4, capture_output=True, check=True,
                                  env={"LC_ALL": "C", "HOME": home or tmp})

    def test_actual_io_and_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            for profile in ('.claude', '.codex'):
                folder = Path(tmp) / profile
                folder.mkdir(mode=0o700)
                def run(data):
                    return self.run_hook(data, tmp, profile[1:])
                detail = folder / gate.LAST
                def event(command, name='Bash'):
                    return json.dumps({'tool_name': name, 'tool_input': {'command': command}}).encode()
                for cmd in (EXAMPLE, METHOD):
                    proc = run(event(cmd))
                    self.assertEqual((proc.stdout, proc.stderr), (b'', b''))
                    self.assertFalse(detail.exists())
                for raw in (b'{', b'\xff', b'[]', b'{}', event(''), event(3),
                            b'['*1500+b']'*1500, event('unset HTTPS_PROXY; echo PRIVATE'),
                            event('Invoke-WebRequest -Proxy PRIVATE', 'PowerShell')):
                    proc = run(raw)
                    self.assertEqual(proc.stderr, b'')
                    self.assertEqual(json.loads(proc.stdout), gate.decision())
                    self.assertEqual(detail.stat().st_mode & 0o777, 0o600)
                    self.assertIn(detail.read_text().strip(), gate.REASONS)
                    self.assertNotIn('PRIVATE', detail.read_text())
                    self.assertEqual(gate.last(folder), gate.REASONS[detail.read_text().strip()])
                self.assertEqual(set(folder.iterdir()), {detail})
                detail.unlink()
                other = folder / 'keep'
                other.write_text('keep')
                detail.symlink_to(other)
                proc = run(event('NO_PROXY=*'))
                self.assertEqual(json.loads(proc.stdout), gate.decision())
                self.assertEqual(other.read_text(), 'keep')
                detail.unlink()
                detail.mkdir()
                proc = run(event('NO_PROXY=*'))
                self.assertEqual(proc.stderr, b'')
                self.assertEqual(json.loads(proc.stdout), gate.decision())
                self.assertEqual(set(folder.iterdir()), {detail, other})

    def test_last_denial_uses_the_correct_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / ".local/state/wsl-agent-privacy/claude/.claude"
            folder.mkdir(mode=0o700, parents=True)
            gate.remember(folder, gate.DIRECT)
            proc = subprocess.run(["/usr/bin/python3", "-I", guard.__file__, "last-denial"],
                                  capture_output=True, env={"HOME": tmp}, check=True)
            self.assertEqual(proc.stdout.decode().strip(), gate.REASONS[gate.DIRECT])
            self.assertFalse(proc.stderr)

    def test_packaged_hook_inside_namespace(self):
        import os
        import socket
        with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as server:
            home = Path(tmp)
            state = home / "state"
            original = Path.cwd()
            os.chdir(home)
            try:
                with mock.patch.object(guard, "HOME_DIR", home), mock.patch.object(guard, "STATE_DIR", state):
                    cfg = {"ports": {"claude": 12345}}
                    relay = home / "relay.sock"
                    server.bind(str(relay))
                    native = Path("/usr/bin/true")
                    for enabled in (False, True):
                        if enabled:
                            cfg["command_guard"] = True
                        runtime = home / str(enabled)
                        runtime.mkdir()
                        cmd, env, _ = guard.prepare_namespace(cfg, "claude", [], runtime, relay,
                                                              native, native, False)
                        index = cmd.index("--settings")
                        settings = json.loads(cmd[index + 1])
                        self.assertEqual(settings["env"]["HTTPS_PROXY"], env["HTTPS_PROXY"])
                        self.assertEqual("hooks" in settings, enabled)
            finally:
                os.chdir(original)
            profile = state / "claude/.claude"
            profile.mkdir(mode=0o700)
            hook, = settings["hooks"]["PreToolUse"][0]["hooks"]
            cmd[index - 1:] = [hook["command"], *hook["args"]]
            for sample in (EXAMPLE, DENIED[0]):
                event = json.dumps({"tool_input": {"command": sample}}).encode()
                proc = subprocess.run(cmd, env=env, input=event, capture_output=True, timeout=12)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertFalse(proc.stderr)
                if sample == EXAMPLE:
                    self.assertFalse(proc.stdout)
                else:
                    self.assertEqual(json.loads(proc.stdout), gate.decision())
            self.assertEqual(gate.last(profile), gate.REASONS[gate.ADDRESS])


if __name__ == '__main__':
    unittest.main()
