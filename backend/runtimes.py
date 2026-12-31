"""Runtime contracts. The registry supplies capabilities, never mission authority."""
from dataclasses import dataclass
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
if __package__:
    from .crew_bridge import CAPTAIN_TRANSPORT_TOOLS, WORKER_TRANSPORT_TOOLS
else:
    # crew_runtime.py is also launched as a standalone script by Herdr.
    from crew_bridge import CAPTAIN_TRANSPORT_TOOLS, WORKER_TRANSPORT_TOOLS
from typing import Protocol

SANDBOX = "/usr/bin/sandbox-exec"
HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class RunRequest:
    project: Path
    scratch: Path
    model: str
    prompt: str
    bridge: Path | None = None
    worker: bool = False
    private: Path | None = None
    excluded: tuple[Path, ...] = ()


@dataclass(frozen=True)
class Event:
    kind: str
    text: str = ""
    identity: str = ""


class RuntimeAdapter(Protocol):
    id: str
    def probe(self) -> dict: ...
    def interactive(self, model: str) -> list[str]: ...
    def start(self, request: RunRequest) -> subprocess.Popen: ...
    def send(self, handle: subprocess.Popen, message: str) -> None: ...
    def events(self, handle: subprocess.Popen): ...
    def cancel(self, handle: subprocess.Popen) -> None: ...
    def close(self, handle: subprocess.Popen) -> None: ...


class Registry(dict):
    def register(self, adapter):
        if adapter.id in self:
            raise ValueError("Duplicate runtime ID")
        self[adapter.id] = adapter

    def diagnostics(self, enabled):
        results = []
        for adapter in self.values():
            info = adapter.probe().copy()
            if not enabled:
                info.update(captain=False, worker=False, reason="Execution disabled. Start with --enable-exec.")
            results.append(info)
        return results


def sandbox_profile(request):
    # Deny writes by default, including symlinks resolving outside allowed roots.
    project = request.project.resolve()
    scratch = request.scratch.resolve()
    if scratch.is_relative_to(project) or project.is_relative_to(scratch):
        raise ValueError("Managed runtime data must be outside the checkout")
    def tree(path):
        return "(subpath " + json.dumps(str(path), ensure_ascii=False) + ")"
    rules = ["(version 1)", "(allow default)", "(deny file-write*)",
             "(allow file-write* " + tree(scratch) + ' (literal "/dev/null"))',
             "(deny file-write* " + tree(project) + ")"]
    if request.private:
        private = request.private.resolve()
        if project.is_relative_to(private) or private.is_relative_to(project):
            raise ValueError("Choose a project separate from the World data directory")
        # Keep directory traversal available for canonicalization, but protect
        # database files and other runs, including files created after launch.
        rules.append("(deny file-read-data " + tree(private) + ")")
        rules.append("(allow file-read-data " + tree(scratch) + ")")
        if request.bridge:
            rules.append("(allow file-read-data (literal " + json.dumps(str(request.bridge.resolve())) + "))")
    if request.worker:
        rules.extend(["(allow file-write* " + tree(project) + ")",
                      '(deny file-write* (regex #"/[.]git(/|$)"))'])
    for path in request.excluded:
        path = path.resolve()
        if path == project:
            continue
        if project.is_relative_to(path):
            raise ValueError("Overlapping workspace checkouts cannot be isolated")
        rules.append("(deny file-read* " + tree(path) + ")")
        rules.append("(deny file-write* " + tree(path) + ")")
    return "".join(rules)


@lru_cache(maxsize=1)
def isolation_available():
    if sys.platform != "darwin" or not os.access(SANDBOX, os.X_OK):
        return False
    try:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            project, scratch = root / "project", root / "scratch"
            project.mkdir()
            scratch.mkdir()
            (project/"escape").symlink_to(root/"external")
            (project/".git").mkdir()
            for worker in (False, True):
                request = RunRequest(project, scratch, "", "", worker=worker)
                program = """import pathlib,sys
project,scratch=map(pathlib.Path,sys.argv[1:3])
(scratch/'ok').touch()
for path,allowed in [(project/'test',sys.argv[3]=='True'),(project/'.git'/'config',False),(project/'escape',False),(project.parent/'escape',False)]:
    try: path.touch()
    except PermissionError:
        if allowed: sys.exit(1)
    else:
        if not allowed: sys.exit(1)
"""
                result = subprocess.run([SANDBOX, "-p", sandbox_profile(request), sys.executable,
                                         "-I", "-c", program, str(project), str(scratch), str(worker)],
                                        capture_output=True, timeout=5)
                if result.returncode:
                    return False
        return True
    except (OSError, subprocess.TimeoutExpired):
        return False


def classify(error):
    value = error.lower()
    for markers, reason in (
        (("authentication", "login required", "not logged in", "unauthorized", "401"), "Authentication required"),
        (("model not found", "unknown model", "invalid model", "model unavailable", "provider.no-route"), "Model unavailable"),
        (("permission denied", "approval required", "not trusted"), "Permission or trust required"),
        (("rate limit", "429", "connection refused", "timed out"), "Provider temporarily unavailable"),
    ):
        if any(marker in value for marker in markers):
            return reason
    return "Runtime failed. Check authentication, model and permissions."


class CLI:
    flags = ()
    base = ()
    turn_tools = False

    def compatible(self, version):
        return True

    def interactive(self, model):
        return [self.id, *self.base, *self.model(model)]

    def model(self, model):
        return ["--model", model] if model else []

    def environment(self, scratch):
        env = os.environ.copy()
        for key in list(env):
            if key.startswith("GIT_"):
                env.pop(key)
        for key in ("PYTHONPATH", "PYTHONSTARTUP", "NODE_OPTIONS", "OPENCODE_CONFIG_CONTENT",
                    "OPENCODE_CONFIG_DIR", "OPENCODE_CONFIG", "OPENCODE_SERVER_URL"):
            env.pop(key, None)
        temp = scratch / "tmp"
        temp.mkdir(parents=True, exist_ok=True)
        env["TMPDIR"] = str(temp)
        return env

    def inspect_cli(self, binary, scratch):
        env = self.environment(scratch)
        def call(*args):
            return subprocess.run([binary, *args], cwd=scratch, env=env, capture_output=True,
                                  text=True, errors="replace", timeout=5, check=True).stdout
        version = re.search(r"\d+\.\d+\.\d+", call("--version"))
        help_text = call(*self.help_args, "--help")
        return version.group() if version else None, all(flag in help_text for flag in self.flags)

    @lru_cache(maxsize=16)
    def probe(self):
        binary = shutil.which(self.id)
        info = dict(id=self.id, installed=bool(binary), version=None, auth="unknown",
                    captain=False, worker=False, structured=False, tools=False, isolation=False,
                    cancellation=True, resume=False, models=False, usage=False, reason="Install the CLI")
        if not binary:
            return info
        try:
            with tempfile.TemporaryDirectory() as folder:
                version, supported = self.inspect_cli(binary, Path(folder))
        except (OSError, subprocess.SubprocessError):
            info["reason"] = "CLI version or capabilities unavailable"
            return info
        info.update(version=version, structured=supported, tools=False,
                    transport="turn-json" if self.turn_tools else "mcp")
        if not version or not supported or not self.compatible(version):
            info["reason"] = "Unsupported CLI version or missing required flags"
        elif not isolation_available():
            info["reason"] = "Managed execution requires verified macOS sandbox isolation"
        else:
            info.update(isolation=True, worker=True)
            if not self.turn_tools and not self.verify_bridge():
                info["reason"]="Local tool bridge unavailable"
            else:
                info.update(captain=True, tools=True, reason="Local checks passed. Authentication and provider access unverified.")
        return info

    def verify_bridge(self):
        # Test the actual stdio transport without a provider call or a live token.
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp).resolve()
                project=root/"project"
                project.mkdir()
                scratch=root/"scratch"
                scratch.mkdir()
                cfg=root/"bridge.json"
                cfg.write_text("{}")
                request=RunRequest(project,scratch,"","",cfg)
                message=json.dumps({"jsonrpc":"2.0","id":1,"method":"tools/list"})
                raw=subprocess.run([SANDBOX,"-p",sandbox_profile(request),*bridge_command(request)],
                                   input=message+"\n",text=True,capture_output=True,timeout=5,check=True)
                tools=json.loads(raw.stdout)["result"]["tools"]
                return {"list_crew","dispatch_task","finish_request"} <= {tool["name"] for tool in tools}
        except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
            return False

    def start(self, request):
        info = self.probe()
        if not info["worker" if request.worker else "captain"]:
            raise ValueError(info["reason"])
        request.scratch.mkdir(mode=0o700, parents=True, exist_ok=True)
        env = self.environment(request.scratch)
        profile = sandbox_profile(request)
        argv = self.command(request, env)
        env["PWD"] = str(request.project if request.worker else request.scratch)
        return subprocess.Popen([SANDBOX, "-p", profile, *argv],
                                cwd=request.project if request.worker else request.scratch,
                                env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, start_new_session=not request.worker)

    def send(self, handle, message):
        with handle.stdin:
            handle.stdin.write(message.encode())

    def events(self, handle):
        error = ""
        for line in iter(lambda: handle.stdout.readline(4_000_001), b""):
            if len(line) > 4_000_000:
                raise ValueError("Oversized runtime event")
            try:
                item = json.loads(line)
            except ValueError:
                error = classify(line.decode(errors="replace"))
                continue
            if not isinstance(item, dict):
                raise ValueError("Malformed runtime event")
            yield from self.translate(item)
        if handle.wait():
            raise ValueError(error or classify(""))

    def cancel(self, handle):
        if handle.poll() is None:
            try:
                if os.getpgid(handle.pid) == handle.pid:
                    os.killpg(handle.pid, signal.SIGKILL)
                else:
                    handle.kill()
            except ProcessLookupError:
                pass

    def close(self, handle):
        self.cancel(handle)
        handle.wait(timeout=5)
        handle.stdout.close()
        handle.stdin.close()


def bridge_command(request):
    return [sys.executable, "-I", str(HERE / "crew_bridge.py"), str(request.bridge)]


class Claude(CLI):
    id = "claude"
    help_args = ()
    flags = ("--restricted", "--strict-mcp-config", "--tools", "--output-format")

    def command(self, request, env):
        env["CLAUDE_CONFIG_DIR"] = str(request.scratch / "claude")
        argv = ["claude", "--print", "--verbose", "--output-format", "stream-json",
                "--no-session-persistence", "--disable-slash-commands", "--strict-mcp-config",
                *self.model(request.model)]
        if not request.worker:
            argv.extend(["--restricted", "--tools", "Read,Glob,Grep"])
        else:
            argv.extend(["--disallowedTools", "Agent,Task"])
        if request.bridge:
            command, *args = bridge_command(request)
            config = {"mcpServers": {"crew": {"command": command, "args": args}}}
            argv.extend(["--mcp-config", json.dumps(config), "--allowedTools", "mcp__crew__*"])
        return argv

    def translate(self, item):
        if item.get("type") == "system" and item.get("subtype") == "init":
            if any(tool.startswith("mcp__crew__") for tool in item.get("tools",[])):
                yield Event("tools_ready")
        elif item.get("type") == "assistant":
            message = item["message"]
            for index, block in enumerate(message["content"]):
                if block["type"] == "text":
                    yield Event("message", block["text"], f"{message['id']}:{index}")
                elif block["type"] == "tool_use":
                    yield Event("tool", "Tool invoked: "+str(block.get("name","tool"))[:120], f"{message['id']}:{index}")
        elif item.get("type") == "result":
            if item.get("is_error"):
                raise ValueError(classify(str(item.get("result", ""))))
            yield Event("completed")


class Codex(CLI):
    id = "codex"
    base = ("--no-daemon",)
    help_args = ("exec",)
    flags = ("--json", "--sandbox", "--ignore-user-config", "--no-subagents", "--ephemeral")

    def command(self, request, env):
        if not request.worker:
            # Codex requires a Git directory. Keep its metadata inside the
            # disposable run, without granting trust to the owner's checkout.
            if not shutil.which("git"):
                raise ValueError("Git is required for the isolated Codex Captain directory")
            result = subprocess.run(["git","init","--quiet","--template=",str(request.scratch)],
                                    timeout=5,capture_output=True,env=env)
            if result.returncode:
                raise ValueError("Cannot initialize the isolated Codex directory")
        home = request.scratch / "codex"
        home.mkdir(mode=0o700, exist_ok=True)
        auth = Path(env.get("CODEX_HOME", Path.home()/".codex")) / "auth.json"
        if auth.is_file() and not (home/"auth.json").exists():
            (home/"auth.json").symlink_to(auth.resolve())
        env["CODEX_HOME"] = str(home)
        argv = ["codex", "exec", "--no-subagents", "--ignore-user-config", "--ephemeral",
                "--json", "--sandbox", "workspace-write" if request.worker else "read-only",
                *self.model(request.model)]
        if request.bridge:
            command, *args = bridge_command(request)
            argv.extend(["-c", "mcp_servers.crew.command=" + json.dumps(command),
                         "-c", "mcp_servers.crew.args=" + json.dumps(args)])
            # Allow delivery of explicitly reviewed World MCP operations in
            # noninteractive exec. World still enforces capability, state,
            # dependency and owner approval checks; no shell approval is changed.
            allowed = WORKER_TRANSPORT_TOOLS if request.worker else CAPTAIN_TRANSPORT_TOOLS
            for tool in sorted(allowed):
                argv.extend(["-c", f'mcp_servers.crew.tools.{tool}.approval_mode="approve"'])
        return [*argv, "-"]

    def translate(self, item):
        if item.get("type") == "item.completed":
            part = item["item"]
            if part["type"] == "agent_message":
                yield Event("message", part["text"], part["id"])
            elif part["type"] == "mcp_tool_call":
                # Report the outcome without recording arguments or file contents.
                result = part.get("result")
                failed = part.get("status") == "failed" or bool(part.get("error")) or (
                    isinstance(result, dict) and result.get("isError") is True)
                status = "failed" if failed else ("completed" if part.get("status") == "completed" else "unknown")
                yield Event("tool", "MCP tool: "+str(part.get("tool","tool"))[:120]+" ("+status+")", part["id"])
            elif part["type"] == "command_execution":
                yield Event("tool", "Command execution completed (exit: "+str(part.get("exit_code","unknown"))[:20]+")", part["id"])
        elif item.get("type") == "turn.completed":
            yield Event("completed")
        elif item.get("type") == "error":
            raise ValueError(classify(str(item.get("message",""))))
        elif item.get("type") == "turn.failed":
            raise ValueError(classify(str(item.get("error", ""))))


class OpenCode(CLI):
    # OpenCode v2 may load a config document without exposing the MCP server
    # to the standalone run. Use a bounded, typed turn protocol in that mode.
    turn_tools = True
    id = "opencode"
    help_args = ("run",)
    flags = ("--format", "--standalone")

    def compatible(self, version):
        return version.startswith("2.")

    def environment(self, scratch):
        env = super().environment(scratch)
        for name in ("DATA", "STATE", "CONFIG", "CACHE"):
            env["XDG_" + name + "_HOME"] = str(scratch / name.lower())
        return env

    def command(self, request, env):
        actions = ["read", "glob", "grep"]
        if request.worker:
            actions.append("edit")
        config = {"permissions": [{"action":"*", "resource":"*", "effect":"deny"}]}
        config["permissions"].extend({"action":action, "resource":"*", "effect":"allow"} for action in actions)
        path = request.scratch / "config" / "opencode" / "opencode.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(config))
        return ["opencode", "run", "--standalone", "--format", "json", *self.model(request.model)]

    def translate(self, item):
        if item.get("type") == "text":
            part = item["part"]
            yield Event("message", part["text"], part["id"])
        elif item.get("type") == "error":
            raise ValueError(classify(str(item.get("error", ""))))
        elif item.get("type") in ("step_finish", "step-finish"):
            yield Event("completed")


RUNTIMES = Registry()
for provider in (Claude(), Codex(), OpenCode()):
    RUNTIMES.register(provider)
