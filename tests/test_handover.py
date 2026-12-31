import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from backend.adapter_sdk import Catalog
from backend.handover import snapshot
from backend.runtimes import Event
from backend.server import App
from backend.store import Store
from test_backend import Fake, config


MANIFEST = dict(id="sample", manifestVersion=1, adapterApiVersion="1.0",
                adapterVersion="1.0.0", driver="reference", permissions=[], roles=["worker"])


class Transfers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.store = Store(self.path/"db")
        cfg = config(self.path)
        cfg["spaces"][0]["allowed"] += ["codex","opencode"]
        self.store.put(cfg,0)
        self.app = App(self.store,Fake(self.path),True)
        self.crew = self.app.crew
        self.crew.port = 8080
        self.crew.adapters = {}
        for name in cfg["spaces"][0]["allowed"]:
            adapter = Mock()
            adapter.probe.return_value = dict(captain=True,worker=True,structured=True,
                                              isolation=True,cancellation=True,tools=True)
            adapter.start.side_effect = lambda request: request
            adapter.events.side_effect = self.ack
            self.crew.adapters[name] = adapter
        self.scope = dict(workspace="office",repo="repo",worker=0)
        self.addr = self.app.session(dict(self.scope,action="new"))["address"]
        self.crew.managed.send = Mock()
        self.app.session(dict(self.scope,action="send",prompt="Keep dependencies"))
        self.root = self.crew.active(self.addr)
        self.grant(self.addr,"source")
        self.q = dict(self.scope,id=self.root["id"],epoch=1,source=self.addr,runtime="codex",model="")
        self.task = dict(worker=1,title="Check",requirements="Run",criteria="Report",key="unique",depends=[])

    def grant(self, address, token):
        with self.store.db() as db:
            db.execute("UPDATE captain_sessions SET token_hash=? WHERE address=?",
                       (hashlib.sha256(token.encode()).hexdigest(),address))

    def ack(self, request):
        self.assertIsNone(request.bridge)
        digest = hashlib.sha256(request.prompt.split("\n",1)[1].encode()).hexdigest()
        yield Event("message",digest,"ack")
        yield Event("completed")

    def preview(self, **opts):
        q = {**self.q,**opts}
        result = self.app.mission(dict(q,action="handover_preview"))
        return dict(q,action="handover_confirm",ticket=result["ticket"],confirm=True)

    def test_transfer_chain_and_replay(self):
        task = self.crew.call("source","dispatch_task",self.task)
        second = dict(self.task,key="next",depends=[task["id"]])
        self.crew.call("source","dispatch_task",second)
        self.app.core.launch_command = Mock(return_value="worker-one")
        self.app.core.rows.append(dict(address="worker-one",cwd=str(self.path),status="working",labels={}))
        decision = self.crew.rows("SELECT id FROM decisions WHERE mission=?",(task["id"],))[0]
        self.app.mission(dict(workspace="office",id=task["id"],action="approve",decision=decision["id"]))
        folder = self.crew.folder(task["id"])
        worker_token = json.loads((folder/"bridge.json").read_text())["token"]
        (folder/"started").write_text("{}")
        self.crew.tick()
        self.assertEqual(self.store.mission(task["id"])["status"],"running")
        self.store.event(self.addr,"run",self.root["id"],"claude","message","1","Context Bearer private")
        children = self.crew.rows("SELECT * FROM missions WHERE parent=?", (self.root["id"],))
        q = self.preview()
        result = self.app.mission(q)
        self.assertEqual(result,self.app.mission(q))
        self.assertEqual(result["epoch"],2)
        with self.assertRaises(ValueError):
            self.crew.call("source","dispatch_task",self.task)
        addr = result["address"]
        self.grant(addr,"new")
        self.assertEqual(self.crew.call("new","dispatch_task",self.task)["id"],task["id"])
        self.assertEqual(children,self.crew.rows("SELECT * FROM missions WHERE parent=?", (self.root["id"],)))
        report = dict(outcome="delivered",summary="Checked",changes="None",tests="Tests passed",blockers="")
        self.assertTrue(self.crew.call(worker_token,"report_result",report)["recorded"])
        (folder/"pending").rename(folder/"result")
        (folder/"messages").write_text(json.dumps({"m1":"worker dialogue"}))
        self.app.core.rows[-1]["status"] = "done"
        self.crew.tick()
        self.assertEqual(self.crew.managed.send.call_args.args[0],addr)
        self.assertEqual(self.store.mission(task["id"])["status"],"review")
        self.app.core.launch_command.assert_called_once()
        self.crew.call("new","accept_result",dict(id=task["id"]))
        third = self.app.mission(self.preview(runtime="opencode",source=addr,epoch=2))
        self.assertEqual(third["epoch"],3)
        self.assertEqual(self.app.mission(q),result)
        current = self.crew.active(third["address"])
        body = snapshot(self.crew,current)
        for value in ("Tests passed","accepted","pending","Context","unique","next","worker dialogue"):
            self.assertIn(value,body)
        self.assertNotIn("Bearer private",body)
        self.assertEqual(len(self.crew.rows("SELECT * FROM captain_audit WHERE action LIKE 'committed:%'")),2)
        restarted = App(Store(self.store.path),self.app.core,True)
        self.assertEqual(snapshot(restarted.crew,current),body)

    def test_race_and_fence(self):
        one,two = self.preview(),self.preview(runtime="opencode")
        started,release = threading.Event(),threading.Event()
        def wait(request):
            started.set()
            release.wait(3)
            yield from self.ack(request)
        self.crew.adapters["codex"].events.side_effect = wait
        results = []
        thread = threading.Thread(target=lambda:results.append(self.app.mission(one)))
        thread.start()
        try:
            self.assertTrue(started.wait(2))
            with self.assertRaises(ValueError):
                self.app.mission(two)
            with self.assertRaises(ValueError):
                self.crew.call("source","request_input",dict(question="late"))
        finally:
            release.set()
            thread.join(4)
        self.assertEqual(results[0]["status"],"committed")
        with self.assertRaises(ValueError):
            self.app.mission(two)

    def test_atomic_switch_rollback(self):
        q = self.preview()
        with patch.object(self.crew.managed,"revoke",side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.app.mission(q)
        self.assertEqual(self.store.binding(("office","repo",0)),self.addr)
        self.assertEqual(self.crew.active(self.addr)["epoch"],1)
        self.assertEqual(len(self.store.all_conversations()),1)
        self.assertEqual(self.app.mission(q)["status"],"failed")
        self.assertEqual(self.crew.call("source","dispatch_task",self.task)["status"],"approval")

    def test_cancel_failure_crash(self):
        q = self.preview()
        for change in (dict(workspace="other"),dict(runtime="opencode"),dict(confirm=False),dict(epoch=2)):
            with self.assertRaises(ValueError):
                self.app.mission({**q,**change})
        self.app.mission(dict(q,action="handover_cancel"))
        self.assertEqual(self.app.mission(q)["status"],"canceled")
        adapter = self.crew.adapters["codex"]
        adapter.events.side_effect = lambda r: [Event("completed")]
        with self.assertRaises(ValueError):
            self.app.mission(self.preview())
        self.assertEqual(self.crew.active(self.addr)["epoch"],1)
        q = self.preview()
        adapter.start.side_effect = SystemExit
        with self.assertRaises(SystemExit):
            self.app.mission(q)
        restarted = App(Store(self.store.path),self.app.core,True)
        self.assertEqual(restarted.mission(q)["status"],"interrupted")
        self.assertEqual(restarted.crew.active(self.addr)["epoch"],1)

    def test_old_decision_and_epoch(self):
        decision = self.crew.call("source","request_owner_approval",dict(question="Proceed?"))
        self.app.mission(self.preview())
        with self.assertRaises(ValueError):
            self.app.mission(dict(self.scope,action="approve",id=self.root["id"],decision=decision["id"]))
        addr = self.store.mission(self.root["id"])["address"]
        self.grant(addr,"new")
        with self.store.db() as db:
            db.execute("UPDATE missions SET epoch=epoch+1 WHERE id=?", (self.root["id"],))
        with self.assertRaises(ValueError):
            self.crew.call("new","get_task_status",{})

    def test_catalog(self):
        catalog = Catalog(self.store)
        q = dict(trusted=True,action="register",manifest=MANIFEST)
        for change in (dict(id="claude"),dict(adapterApiVersion="2"),dict(roles=["captain"]),
                       dict(permissions=["shell"]),dict(executable="/bin/sh"),dict(args=[";"]),
                       dict(manifestVersion=True),dict(id="../fixture")):
            with self.assertRaises(ValueError):
                catalog.change(dict(q,manifest={**MANIFEST,**change}))
        with self.assertRaises(ValueError):
            catalog.change(dict(q,trusted=False))
        catalog.change(q)
        with self.assertRaises(ValueError):
            catalog.change(q)
        self.assertFalse(Catalog(Store(self.store.path))["sample"].probe()["captain"])
        folder = self.path/"attempt"
        folder.mkdir()
        (folder/"input.json").write_text(json.dumps(dict(member=dict(runtime="sample",model=""),
                                                        adapterManifest=MANIFEST)))
        subprocess.run([sys.executable,"backend/crew_runtime.py",str(folder)],check=True,capture_output=True)
        self.assertIn("No work performed", (folder/"result").read_text())
        for action in ("disable","enable","remove"):
            catalog.change(dict(id="sample",action=action,trusted=True))
            self.assertEqual("sample" in catalog,action=="enable")

    def test_v1_backup_and_upgrade(self):
        path = self.path/"legacy"
        with patch("backend.handover.migrate"):
            legacy = Store(path)
        with legacy.db() as db:
            db.execute("INSERT INTO missions(id,kind,status,address) VALUES('legacy','request','waiting','old')")
        backup = self.path/"backup"
        legacy.backup(backup)
        upgraded = Store(path)
        recovery, = self.path.glob("legacy.v1-*.bak")
        with sqlite3.connect(recovery) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],1)
            self.assertEqual(db.execute("SELECT address FROM missions").fetchone()[0],"old")
        self.assertEqual(upgraded.mission("legacy")["epoch"],1)
        with sqlite3.connect(backup) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],1)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
        self.assertEqual(Store(backup).mission("legacy"),upgraded.mission("legacy"))

    def test_reference_captain_and_restricted_tools(self):
        catalog = Catalog(self.store)
        manifest = dict(MANIFEST,roles=["worker","captain"],permissions=["list_crew"])
        catalog.change(dict(action="register",trusted=True,manifest=manifest))
        cfg = self.store.get()["config"]
        space = cfg["spaces"][0]
        space["allowed"].append("sample")
        for worker in space["workers"][1:]:
            worker["runtime"] = "sample"
        self.store.put(cfg,1)
        self.crew.adapters = catalog
        del self.crew.managed.send
        q = self.preview(runtime="sample")
        addr = self.app.mission(q)["address"]
        self.grant(addr,"restricted")
        with self.assertRaisesRegex(ValueError,"outside adapter permissions"):
            self.crew.call("restricted","dispatch_task",self.task)
        self.app.session(dict(self.scope,action="send",address=addr,prompt="Continue"))
        limit = time.monotonic()+3
        while addr in self.crew.managed.running and time.monotonic()<limit:
            time.sleep(.01)
        self.assertNotIn(addr,self.crew.managed.running)
        self.assertNotIn(addr,self.crew.managed.issues)
        self.assertIn("Fixture checked crew availability.",str(self.store.replay(addr,0)))
        self.assertEqual(self.crew.active(addr)["status"],"needs_input")

    def test_drift_and_retry(self):
        q = self.preview()
        def drift(request):
            self.store.event(self.addr,"new",self.root["id"],"claude","message","new","late")
            yield from self.ack(request)
        self.crew.adapters["codex"].events.side_effect = drift
        with self.assertRaisesRegex(ValueError,"changed during"):
            self.app.mission(q)
        self.assertEqual(self.app.mission(q)["status"],"failed")
        self.crew.adapters["codex"].events.side_effect = self.ack
        self.assertEqual(self.app.mission(self.preview())["epoch"],2)

    def test_expired_and_invalid_capability(self):
        stale = self.preview()
        self.crew.call("source","dispatch_task",self.task)
        with self.assertRaisesRegex(ValueError,"approved context changed"):
            self.app.mission(stale)
        q = self.preview()
        with self.store.db() as db:
            db.execute("UPDATE transfers SET created=0 WHERE id=?", (q["ticket"],))
        with self.assertRaises(ValueError):
            self.app.mission(q)
        self.crew.adapters["codex"].probe.return_value["tools"] = False
        with self.assertRaises(ValueError):
            self.preview()
        self.crew.adapters["codex"].start.assert_not_called()

    def test_rollback_and_bounded_history(self):
        with self.assertRaises(ValueError):
            self.crew.call("source","dispatch_task",dict(self.task,worker=0))
        self.assertFalse(self.crew.rows("SELECT * FROM captain_audit WHERE action='dispatch_task'"))
        self.store.event(self.addr,"first",self.root["id"],"claude","message","1","X"*80000)
        self.store.event(self.addr,"last",self.root["id"],"claude","message","2","tail")
        context = json.loads(snapshot(self.crew,self.root))
        self.assertTrue(context["olderDialogueOmitted"])
        self.assertEqual(context["dialogue"][-1]["body"],"tail")

