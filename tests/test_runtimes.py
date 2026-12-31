import base64
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from backend.runtimes import RUNTIMES, Registry, Event, RunRequest, sandbox_profile
from backend.server import App, validate
from backend.store import Store
from backend.files import read_scoped_text, save_files, attachment_text_context, ATTACHMENT_CONTEXT_LIMIT
from backend.crew_bridge import handle, READ_ONLY_TOOLS, CAPTAIN_TRANSPORT_TOOLS, WORKER_TRANSPORT_TOOLS, FIELDS
from test_backend import config, Fake


class Adapter:
    def __init__(self, name):
        self.id = name
        self.requests = []
        self.closed = threading.Event()
        self.response = [Event("message", "Result", "one"), Event("message", "Result", "one"),
                         Event("completed")]

    def probe(self):
        return {"captain": True, "worker": True}

    def start(self, request):
        self.requests.append(request)
        return request

    def send(self, handle, message):
        self.token = json.loads(handle.bridge.read_text())["token"]

    def events(self, handle):
        yield from self.response

    def close(self, handle):
        self.closed.set()

    def cancel(self, handle):
        self.closed.set()


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.repo = self.root/"repo"
        self.repo.mkdir()
        self.store = Store(self.root/"data"/"db")
        self.config = config(self.repo)
        self.workspace = self.config["spaces"][0]
        self.workspace["allowed"] = [*RUNTIMES, "fourth"]
        self.scope = {"workspace":"office","repo":"repo","worker":0}
        self.core = Fake(self.repo)
        self.core.launch_command = Mock(return_value="t2")
        self.app = App(self.store,self.core,True)
        self.app.crew.port = 8080
        self.registry = Registry()
        for name in self.workspace["allowed"]:
            self.registry.register(Adapter(name))
        self.app.crew.adapters = self.registry

    def wait(self, addr):
        limit = time.monotonic()+3
        while addr in self.app.crew.managed.running and time.monotonic()<limit:
            time.sleep(.01)
        self.assertNotIn(addr,self.app.crew.managed.running)

    def test_mixed_runtime_contracts(self):
        for captain in self.registry:
            for worker in RUNTIMES:
                with self.subTest(captain=captain,worker=worker):
                    member = self.workspace["workers"][0]
                    member.update(runtime=captain,skill="Read fixture",model="custom")
                    self.workspace["workers"][1]["runtime"] = worker
                    self.store.put(self.config,self.store.get()["revision"])
                    addr = self.app.session({**self.scope,"action":"new"})["address"]
                    adapter = self.registry[captain]
                    def events(handle):
                        task = self.app.crew.call(adapter.token,"dispatch_task",{
                            "key":"task","worker":1,"title":"Check","criteria":"Evidence",
                            "requirements":"Review","depends":[]})
                        self.assertEqual(task["status"],"approval")
                        yield from adapter.response
                    adapter.events = events
                    self.app.session({**self.scope,"action":"send","conversation":addr,"prompt":"Audit"})
                    self.wait(addr)
                    self.assertEqual(adapter.requests[-1].model,"custom")
                    self.assertIn("Read fixture",adapter.requests[-1].prompt)
                    self.assertEqual(self.app.session({**self.scope,"action":"status","conversation":addr})["error"],"")
                    items = self.store.missions("office")
                    task = next(m for m in items if m["parent"] and m["status"]=="approval")
                    self.assertEqual(task["worker"],1)
                    self.assertFalse(self.core.launch_command.called)
                    with self.assertRaises(ValueError):
                        self.app.crew.call(adapter.token,"list_crew",{})
                    self.app.crew.cancel(task)
                    self.app.crew.cancel(self.store.mission(task["parent"]))

    def test_structured_replay_and_saved_configuration(self):
        self.workspace["allowed"] = list(RUNTIMES)
        self.store.put(validate(self.config),0)
        addr = self.app.session({**self.scope,"action":"new","runtime":"codex","model":"chosen"})["address"]
        self.workspace["workers"][0]["runtime"]="opencode"
        self.store.put(validate(self.config),1)
        self.app.session({**self.scope,"action":"send","conversation":addr,"prompt":"Read"})
        self.wait(addr)
        self.assertEqual(self.registry["codex"].requests[-1].model,"chosen")
        app = App(Store(self.store.path),self.core,True)
        events = app.session({**self.scope,"action":"events","conversation":addr})["events"]
        self.assertEqual([e["kind"] for e in events],["owner","started","message","completed"])
        self.assertEqual(app.session({**self.scope,"action":"events","conversation":addr,"after":events[-1]["seq"]})["events"],[])
        with self.assertRaises(ValueError):
            app.session({**self.scope,"action":"events","conversation":addr,"worker":1})
        with self.assertRaises(ValueError):
            app.session({**self.scope,"action":"answer","conversation":addr,"answer":"test"})

    def test_incomplete_delivery_requires_reconciliation(self):
        self.store.put(self.config,0)
        addr = self.app.session({**self.scope,"action":"new"})["address"]
        self.registry["claude"].response = [Event("message","Partial","1")]
        self.app.session({**self.scope,"action":"send","prompt":"Read"})
        self.wait(addr)
        parent = self.app.crew.active(addr)
        self.assertEqual(parent["status"],"uncertain")
        with self.assertRaises(ValueError):
            self.app.session({**self.scope,"action":"send","prompt":"Retry"})
        self.app.mission({"workspace":"office","action":"reconcile","id":parent["id"]})
        self.assertEqual(self.store.mission(parent["id"])["status"],"needs_input")

    def test_turn_transport_validates_schema_and_uses_dispatcher(self):
        self.store.put(self.config,0)
        adapter=self.registry["opencode"]
        adapter.turn_tools=True
        def events(handle):
            message=({"action":"list_crew","arguments":{}} if len(adapter.requests)==1
                     else {"message":"Reviewed the crew"})
            yield Event("message",json.dumps(message),"one")
            yield Event("completed")
        adapter.events=events
        adapter.send=lambda handle,prompt:None
        addr=self.app.session({**self.scope,"action":"new","runtime":"opencode"})["address"]
        self.app.session({**self.scope,"action":"send","prompt":"List the crew"})
        self.wait(addr)
        self.assertEqual(len(adapter.requests),2)
        self.assertEqual([e["kind"] for e in self.store.replay(addr,0)],
                         ["owner","started","tool","message","completed"])
        for invalid in ('{"action":"write","arguments":{}}','{"action":"list_crew","arguments":{"workspace":"other"}}'):
            with self.assertRaises(ValueError):
                self.app.crew.managed.parse_turn(invalid)


    def test_scoped_absolute_path_accepts_root_alias_not_in_project_symlinks(self):
        target=self.repo/"docs"/"requirements.md"
        target.parent.mkdir()
        target.write_text("# Requirements")
        alias=self.root/"temp-alias"
        alias.symlink_to(self.root.resolve(),target_is_directory=True)
        aliased_target=alias/"repo"/"docs"/"requirements.md"
        self.assertEqual(read_scoped_text(self.repo,str(aliased_target))["text"],"# Requirements")
        self.assertEqual(read_scoped_text(self.repo,str(target.resolve()))["path"],"docs/requirements.md")
        inside=self.repo/"inside-alias"
        inside.symlink_to(self.repo.resolve(),target_is_directory=True)
        outside=self.root/"secret.md"
        outside.write_text("outside")
        (self.repo/"escape").symlink_to(outside.resolve())
        protected=self.repo/"other-project"
        protected.mkdir()
        (protected/"secret.md").write_text("protected")
        with self.assertRaises(ValueError):
            read_scoped_text(self.repo,str(alias/"repo"/"other-project"/"secret.md"),(protected,))
        (self.repo/".git").mkdir()
        (self.repo/".git"/"config").write_text("git metadata")
        for denied in (inside/"docs"/"requirements.md",alias/"repo"/"inside-alias"/"docs"/"requirements.md",
                       self.repo/"escape",alias/"secret.md",alias/"repo"/".."/"secret.md",alias/"repo"/".git"/"config"):
            with self.subTest(path=denied),self.assertRaises(ValueError):
                read_scoped_text(self.repo,str(denied))

    def test_managed_scoped_file_access_and_current_attachment(self):
        self.workspace["allowed"]=list(RUNTIMES)
        self.store.put(validate(self.config),0)
        docs=self.repo/"docs"/"requirements"
        docs.mkdir(parents=True)
        target=docs/"requirement-v1.2.0.md"
        target.write_text("# Requirements — text")
        other=self.repo/"other-project"
        other.mkdir()
        (other/"secret.md").write_text("other workspace")
        self.workspace["repositories"].append({"id":"other","name":"Other","path":str(other)})
        self.store.put(validate(self.config),1)
        (self.repo/".git").mkdir()
        (self.repo/".git"/"config").write_text("private Git data")
        (self.repo/"escape").symlink_to(self.store.path)
        (self.repo/"binary").write_bytes(b"\0binary")
        (self.repo/"large").write_text("a"*65537)
        os.link(self.store.path,self.repo/"hardlink")
        adapter=self.registry["codex"]
        def events(handle):
            call=lambda action,path:self.app.crew.call(adapter.token,action,{"path":str(path)})
            self.assertEqual(call("read_project_file","docs/requirements/requirement-v1.2.0.md")["text"],target.read_text())
            self.assertEqual(call("read_project_file",target)["text"],target.read_text())
            self.assertTrue(call("read_project_file","large")["truncated"])
            self.assertEqual(call("read_attachment","notes.md")["text"],"Owner attachment")
            for denied in ("../data/db",self.store.path,".git/config","escape","hardlink","binary","other-project/secret.md"):
                with self.assertRaises(ValueError):
                    call("read_project_file",denied)
            with self.assertRaises(ValueError):
                call("read_attachment",target)
            self.app.crew.call(adapter.token,"finish_request",{"report":"Read and reviewed"})
            yield Event("message","Read and reviewed","one")
            yield Event("completed")
        adapter.events=events
        addr=self.app.session({**self.scope,"action":"new","runtime":"codex"})["address"]
        self.app.session({**self.scope,"action":"send","prompt":"Read requirement","files":[
            {"name":"notes.md","data":base64.b64encode(b"Owner attachment").decode()}]})
        self.wait(addr)
        self.assertIsNone(self.app.crew.active(addr))
        self.assertIn('"text": "Owner attachment"',adapter.requests[-1].prompt)
        self.assertNotIn("other workspace",adapter.requests[-1].prompt)
        self.assertEqual(self.store.missions("office")[0]["status"],"completed")
        self.assertNotIn(addr,self.app.crew.managed.attachments)
        with self.assertRaises(ValueError):
            self.app.crew.call(adapter.token,"read_project_file",{"path":str(target)})
        with self.assertRaises(ValueError):
            self.app.crew.managed.read_attachment(addr,"notes.md")
        with self.assertRaisesRegex(ValueError,"Managed Captain uses Dialogue only"):
            self.app.terminal({**self.scope,"action":"open","conversation":addr})

    def test_standalone_reply_allows_followup_without_auto_completion(self):
        self.workspace["allowed"]=list(RUNTIMES)
        self.store.put(validate(self.config),0)
        addr=self.app.session({**self.scope,"action":"new","runtime":"codex"})["address"]
        self.app.session({**self.scope,"action":"send","prompt":"Read"})
        self.wait(addr)
        root=self.app.crew.active(addr)
        self.assertEqual(root["status"],"needs_input")
        # Simulate the prior release leaving a completed turn in coordinating.
        self.store.transition(root["id"],"needs_input","coordinating")
        self.app.session({**self.scope,"action":"send","prompt":"Try exact path"})
        self.wait(addr)
        self.assertEqual(self.app.crew.active(addr)["id"],root["id"])
        self.assertEqual(self.app.crew.active(addr)["status"],"needs_input")
        self.app.mission({"workspace":"office","action":"cancel","id":root["id"]})
        self.assertIsNone(self.app.crew.active(addr))
        self.app.session({**self.scope,"action":"send","prompt":"New mission"})
        self.wait(addr)
        self.assertNotEqual(self.app.crew.active(addr)["id"],root["id"])

    def test_attachment_context_is_bounded_and_current_turn_only(self):
        data = "# Requirement — Indonesian\n" + "Feature detail\n"*1400
        def upload(name, raw):
            return {"name":name,"data":base64.b64encode(raw).decode()}
        _, items = save_files(self.root/"attachments",[
            upload("requirement-v1.2.0.md", data.encode()),
            upload("too-large.md", b"z"*70000),
            upload("binary", b"\0binary"),
            upload("another.md", b"another selected file")])
        context = attachment_text_context(items)
        payload = context.split("\n[",1)[1]
        records = json.loads("["+payload)
        self.assertLessEqual(len(("["+payload).encode()), ATTACHMENT_CONTEXT_LIMIT)
        self.assertEqual(records[0]["text"],data)
        self.assertFalse(records[0]["truncated"])
        self.assertIn("limit",records[1]["unavailable"])
        self.assertNotIn("text",records[1])
        self.assertIn("Binary",records[2]["unavailable"])
        self.assertEqual(records[3]["text"],"another selected file")
        self.assertEqual(attachment_text_context([]),"")
        # The next owner message does not automatically resend the attachment contents.
        self.workspace["allowed"]=list(RUNTIMES)
        self.store.put(validate(self.config),0)
        addr=self.app.session({**self.scope,"action":"new","runtime":"codex"})["address"]
        adapter=self.registry["codex"]
        self.app.session({**self.scope,"action":"send","prompt":"Read this","files":[upload("notes.md",b"unique content")]})
        self.wait(addr)
        self.assertIn('"text": "unique content"',adapter.requests[-1].prompt)
        self.assertNotIn("unique content",str(self.store.replay(addr,0)))
        self.app.session({**self.scope,"action":"send","prompt":"Continue"})
        self.wait(addr)
        self.assertNotIn("unique content",adapter.requests[-1].prompt)

    def test_mcp_read_only_annotations_and_codex_approval_scope(self):
        tools = {tool["name"]:tool for tool in handle("tools/list",{}, {})["tools"]}
        self.assertEqual({name for name,tool in tools.items() if tool["annotations"]["readOnlyHint"]}, READ_ONLY_TOOLS)
        for name in READ_ONLY_TOOLS:
            self.assertEqual(tools[name]["annotations"],{"readOnlyHint":True,"destructiveHint":False,
                             "idempotentHint":True,"openWorldHint":False})
        scratch=self.root/"scratch"
        scratch.mkdir()
        bridge=self.root/"bridge.json"
        bridge.write_text("{}")
        env={"PATH":os.environ["PATH"],"CODEX_HOME":str(self.root/"absent")}
        request=RunRequest(self.repo,scratch,"","",bridge)
        argv=RUNTIMES["codex"].command(request,env.copy())
        approvals={arg.split(".")[3] for arg in argv if arg.endswith('.approval_mode="approve"')}
        self.assertEqual(approvals,CAPTAIN_TRANSPORT_TOOLS)
        self.assertEqual(approvals,set(FIELDS))
        self.assertNotIn("report_result",approvals)
        self.assertNotIn("default_tools_approval_mode"," ".join(argv))
        self.assertIn("read-only",argv)
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox",argv)
        worker=RunRequest(self.repo,scratch,"","",bridge,worker=True)
        worker_argv=RUNTIMES["codex"].command(worker,env.copy())
        self.assertEqual({arg.split(".")[3] for arg in worker_argv if arg.endswith('.approval_mode="approve"')},
                         WORKER_TRANSPORT_TOOLS)
        self.assertEqual(WORKER_TRANSPORT_TOOLS,{"report_result"})
        self.assertIn("workspace-write",worker_argv)
        self.assertEqual({tool["name"] for tool in handle("tools/list",{}, {"worker":True})["tools"]},
                         WORKER_TRANSPORT_TOOLS)
        self.assertFalse(next(tool for tool in tools.values() if tool["name"]=="dispatch_task")["annotations"]["readOnlyHint"])
        without_bridge=RUNTIMES["codex"].command(RunRequest(self.repo,scratch,"",""),env.copy())
        self.assertFalse(any("approval_mode" in arg for arg in without_bridge))

    def test_codex_launch_access_and_exclusions(self):
        adapter = RUNTIMES["codex"]
        excluded = self.repo / "other-workspace"
        binary = "/usr/local/bin/codex"
        for worker in (False, True):
            scratch = self.root / ("worker" if worker else "captain")
            request = RunRequest(self.repo, scratch, "", "", self.root / "bridge.json",
                                 worker=worker, excluded=(excluded,))
            with (self.subTest(worker=worker),
                  patch.object(adapter, "executable", return_value=(binary, binary)),
                  patch.object(adapter, "_probe", return_value={"worker": True, "captain": True}),
                  patch.dict(os.environ, CODEX_HOME=str(self.root / "absent")),
                  patch("backend.runtimes.subprocess.run", return_value=Mock(returncode=0)),
                  patch("backend.runtimes.subprocess.Popen") as launch):
                adapter.start(request)
                argv = launch.call_args.args[0]
                options = launch.call_args.kwargs
                cwd = self.repo if worker else scratch
                self.assertEqual(options["cwd"], cwd)
                self.assertEqual(options["env"]["PWD"], str(cwd))
                self.assertEqual(options["env"]["GIT_CONFIG_GLOBAL"], os.devnull)
                self.assertEqual(argv[:2], ["/usr/bin/sandbox-exec", "-p"])
                self.assertEqual(argv[3:5], [binary, "exec"])
                self.assertEqual(argv[argv.index("--sandbox")+1],
                                 "workspace-write" if worker else "read-only")
                self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", argv)
                profile = argv[2]
                project = f"(subpath {json.dumps(str(self.repo.resolve()))})"
                grant = "(allow file-write* " + project
                self.assertIn("(deny file-write*)", profile)
                self.assertIn("(deny file-write* " + project, profile)
                self.assertEqual(grant in profile, worker)
                for access in ("read", "write"):
                    deny = f"(deny file-{access}* (subpath {json.dumps(str(excluded.resolve()))})"
                    self.assertGreater(profile.index(deny), profile.find(grant))

    def test_claude_checkout_edits_are_worker_only(self):
        scratch = self.root / "scratch"
        excluded = self.repo / "other-workspace"
        for worker in (False, True):
            for bridge in (None, self.root / "bridge.json"):
                with self.subTest(worker=worker, bridge=bridge):
                    request = RunRequest(self.repo, scratch, "", "", bridge,
                                         worker=worker, excluded=(excluded,))
                    argv = RUNTIMES["claude"].command(request, {})
                    allowed = (argv[argv.index("--allowedTools")+1].split(",")
                               if "--allowedTools" in argv else [])
                    expected = ["Edit(./**)", "Write(./**)"] if worker else []
                    if bridge:
                        expected.append("mcp__crew__*")
                    self.assertEqual(allowed, expected)
                    if not worker:
                        self.assertIn("Read,Glob,Grep", argv)
                    profile = sandbox_profile(request)
                    grant = f'(allow file-write* (subpath "{self.repo.resolve()}")'
                    deny = f'(deny file-write* (subpath "{excluded.resolve()}")'
                    self.assertEqual(grant in profile, worker)
                    self.assertIn(deny, profile)
                    self.assertGreater(profile.index(deny), profile.find(grant))

    def test_standalone_worker_imports(self):
        import subprocess, sys
        backend=Path(__file__).resolve().parents[1]/"backend"
        # Herdr starts the file directly, so Python imports runtimes without
        # a package context instead of importing backend.runtimes.
        result=subprocess.run([sys.executable,"-c","import crew_runtime; assert crew_runtime.RUNTIMES['codex'].id == 'codex'"],
                              cwd=backend,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_codex_tool_log_reports_outcome_without_payload(self):
        for status,error,expected in [("completed",None,"completed"),("failed",{"message":"secret"},"failed"),
                                       ("completed",{"message":"secret"},"failed")]:
            part={"type":"mcp_tool_call","id":"a","tool":"read_attachment","status":status,"error":error,
                  "result":{"content":[{"text":"secret"}]}}
            event=next(RUNTIMES["codex"].translate({"type":"item.completed","item":part}))
            self.assertEqual(event.text,"MCP tool: read_attachment ("+expected+")")
            self.assertNotIn("secret",event.text)

    def test_native_event_translation(self):
        samples = {
            "codex":{"type":"item.completed","item":{"id":"a","type":"agent_message","text":"ok"}},
            "claude":{"type":"assistant","message":{"id":"a","content":[{"type":"text","text":"ok"}]}},
            "opencode":{"type":"text","part":{"id":"a","text":"ok"}},
        }
        for name,item in samples.items():
            self.assertEqual(next(RUNTIMES[name].translate(item)).text,"ok")
        with self.assertRaises(ValueError):
            self.registry.register(Adapter("claude"))
        with self.assertRaises(ValueError):
            sandbox_profile(RunRequest(self.repo,self.repo/"scratch","",""))
