import json
import tempfile
import unittest
from pathlib import Path
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer
from backend.server import handler_for
from backend.orchestration import HERE
from unittest.mock import patch, Mock

from backend.server import App
from backend.store import Store
from test_backend import config, Fake


class DispatcherTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.store = Store(self.path / "db")
        cfg = config(self.path)
        cfg["spaces"][0]["workers"][0]["role"] = "Editor"
        cfg["spaces"][0]["workers"][1]["role"] = "Captain"
        self.store.put(cfg, 0)
        self.core = Fake(self.path)
        self.launches = []
        self.core.launch_command = self.launch
        self.app = App(self.store, self.core, True)
        self.app.crew.port = 8080
        self.scope = {"workspace":"office","repo":"repo","worker":0}
        self.adapters = {"claude":Mock()}
        self.adapters["claude"].probe.return_value = {"captain":True,"worker":True}
        self.app.crew.adapters = self.adapters
        self.addr = self.app.session({**self.scope,"action":"new"})["address"]
        self.register_turn()
        self.app.session({**self.scope,"action":"send","prompt":"Review the example."})
        self.data = {"worker":1,"title":"Audit","requirements":"Check the example",
                     "criteria":"Report the result","depends":[],"key":"audit"}

    def register_turn(self):
        self.app.crew.adapters = self.adapters
        self.app.crew.managed.send = Mock()
        cfg,digest = self.app.crew.bridge_config()
        self.token = json.loads(cfg.read_text())["token"]
        with self.store.db() as db:
            db.execute("UPDATE captain_sessions SET token_hash=? WHERE address=?",(digest,self.addr))

    def approve(self,task):
        if task["status"]!="approval":
            return task
        row = next(m for m in self.store.missions("office") if m["id"]==task["id"])
        decision = next(d for d in row["decisions"] if d["status"]=="pending")
        result = self.app.mission({"workspace":"office","id":task["id"],"action":"approve","decision":decision["id"]})
        return {**task,**result,"attempt":self.store.mission(task["id"])["attempt"]}

    def launch(self, workspace, repo, worker, directory, argv, **options):
        if worker==0:return "t1"
        addr = "test" + str(len(self.launches))
        self.launches.append((worker, argv, options))
        self.core.rows.append({"address":addr,"cwd":directory,"program":"python","status":"unknown","labels":{}})
        return addr

    def call(self, action, **args):
        result = self.app.crew.call(self.token, action, args)
        if action in ("dispatch_task","retry_task"):
            return self.approve(result)
        return result

    def test_history_opt_in_blocks_before_send_and_allows_existing_session(self):
        self.call("finish_request", report="Done")
        cfg = self.store.get()["config"]
        cfg["spaces"][0]["persistHistory"] = False
        self.store.put(cfg, 1)
        before = list(self.core.sent)
        with self.assertRaisesRegex(ValueError, "Enable workspace history"):
            self.app.session({**self.scope,"action":"send","prompt":"New task"})
        self.assertEqual(self.core.sent, before)
        self.assertIsNone(self.app.crew.active(self.addr))
        with self.assertRaisesRegex(ValueError, "Captain dialogue first"):
            self.call("dispatch_task", **self.data)
        cfg["spaces"][0]["persistHistory"] = True
        self.store.put(cfg, 2)
        self.app.session({**self.scope,"action":"send","prompt":"New task"})
        self.assertIsNotNone(self.app.crew.active(self.addr))
        self.register_turn()
        self.assertEqual(self.call("dispatch_task", **self.data)["status"], "dispatching")

    def enable_auto(self, enabled=True):
        cfg=self.store.get()["config"]
        cfg["spaces"][0]["autoDispatch"]=enabled
        self.store.put(cfg,self.store.get()["revision"])

    def test_auto_dispatch_is_opt_in_and_idempotent(self):
        self.enable_auto()
        first=self.app.crew.call(self.token,"dispatch_task",self.data)
        self.assertEqual(first["status"],"queued")
        self.assertEqual(self.launches,[])
        again=self.app.crew.call(self.token,"dispatch_task",self.data)
        self.assertEqual(again["id"],first["id"])
        row=self.store.mission(first["id"])
        decisions=self.app.crew.rows("SELECT * FROM decisions WHERE mission=?",(row["id"],))
        self.assertEqual(len(decisions),1)
        self.assertEqual(decisions[0]["status"],"auto_approve")
        self.assertIsNotNone(decisions[0]["resolved"])
        self.app.crew.tick()
        self.assertEqual(self.store.mission(first["id"])["status"],"dispatching")
        self.app.crew.tick()
        self.assertEqual(len(self.launches),1)

    def test_auto_dependencies_revocation_and_manual_owner_decisions(self):
        self.enable_auto()
        first=self.app.crew.call(self.token,"dispatch_task",self.data)
        second=self.app.crew.call(self.token,"dispatch_task",{**self.data,"worker":2,"key":"next","depends":[first["id"]]})
        self.app.crew.tick()
        self.assertEqual(self.store.mission(second["id"])["status"],"blocked")
        self.enable_auto(False)
        self.assertEqual(self.store.mission(second["id"])["status"],"approval")
        rows=self.app.crew.rows("SELECT status FROM decisions WHERE mission=? ORDER BY rowid",(second["id"],))
        self.assertEqual([r["status"] for r in rows],["auto_revoked","pending"])
        self.assertEqual(self.store.mission(first["id"])["status"],"dispatching")
        self.enable_auto()
        self.app.crew.tick()
        self.assertEqual(self.store.mission(second["id"])["status"],"approval")
        self.assertEqual(len(self.launches),1)
        self.assertEqual(self.app.crew.call(self.token,"request_owner_approval",{"question":"Proceed?"})["status"],"approval")

    def test_auto_sensitive_task_still_manual(self):
        self.enable_auto()
        item=self.app.crew.call(self.token,"dispatch_task",{**self.data,"requirements":"Git push to remote"})
        self.assertEqual(item["status"],"approval")
        self.assertEqual(self.launches,[])

    def test_auto_retry_has_fresh_attempt_approval(self):
        self.enable_auto()
        first=self.app.crew.call(self.token,"dispatch_task",self.data)
        self.app.crew.tick()
        folder=self.app.crew.folder(first["id"])
        (folder/"result").write_text(json.dumps({"status":"review","note":"First attempt"}))
        self.app.crew.tick()
        result=self.app.crew.call(self.token,"reject_result",{"id":first["id"],"feedback":"Try again","key":"repeat"})
        self.assertEqual(result["status"],"queued")
        rows=self.app.crew.rows("SELECT * FROM decisions WHERE mission=? AND action='worker_launch' ORDER BY rowid",(first["id"],))
        self.assertEqual([json.loads(r["scope"])["attempt"] for r in rows],[1,2])
        self.assertEqual([r["status"] for r in rows],["auto_approve","auto_approve"])
        self.app.crew.tick()
        self.assertEqual(len(self.launches),2)

    def test_decision_scope_and_revision(self):
        task=self.app.crew.call(self.token,"dispatch_task",self.data)
        self.assertEqual(task["status"],"approval")
        self.assertEqual(self.launches,[])
        row=next(m for m in self.store.missions("office") if m["id"]==task["id"])
        decision=row["decisions"][0]
        with self.assertRaises(ValueError):
            self.app.mission({"workspace":"other","action":"approve","id":task["id"],"decision":decision["id"]})
        self.approve(task)
        with self.assertRaises(ValueError):
            self.app.mission({"workspace":"office","action":"approve","id":task["id"],"decision":decision["id"]})
        folder=self.app.crew.folder(task["id"])
        (folder/"result").write_text(json.dumps({"status":"review","note":"First attempt"}))
        self.app.crew.tick()
        args={"id":task["id"],"feedback":"Try again","key":"revision"}
        self.assertEqual(self.call("reject_result",**args)["status"],"approval")
        self.assertEqual(self.call("reject_result",**args)["status"],"approval")
        self.assertEqual(len(self.launches),1)
        self.approve(self.store.mission(task["id"]))
        payload=json.loads((self.app.crew.attempt_folder(task,2)/"input.json").read_text())
        self.assertEqual(payload["feedback"],"Try again")

    def test_assignment_dependency_review_restart(self):
        self.assertEqual(len(self.call("list_crew")), 9)
        first = self.call("dispatch_task", **self.data)
        self.assertEqual(first["status"], "dispatching")
        self.assertEqual(self.call("dispatch_task", **self.data)["id"], first["id"])
        second = self.call("dispatch_task", **{**self.data,"worker":2,"key":"qa","depends":[first["id"]]})
        self.assertEqual(second["status"], "blocked")
        self.app = App(Store(self.store.path), self.core, True)
        self.register_turn()
        folder = self.app.crew.folder(first["id"])
        (folder / "started").write_text("{}")
        self.app.crew.tick()
        self.assertEqual(self.store.mission(first["id"])["status"], "running")
        with self.assertRaises(ValueError):
            self.call("finish_request", report="premature")
        (folder / "result").write_text(json.dumps({"status":"review","note":"Checked example, no edits."}))
        self.app.crew.tick()
        self.assertEqual(self.call("get_task_result",id=first["id"])["status"], "review")
        self.call("accept_result",id=first["id"])
        self.app.crew.tick()
        self.assertEqual([x[0] for x in self.launches], [1,2])
        stages = next(r["events"] for r in self.store.missions("office") if r["id"]==first["id"])
        self.assertEqual([r["status"] for r in stages],["approval","queued","dispatching","running","review","completed"])

    def test_eligibility_authority_and_duplicates(self):
        with self.assertRaises(ValueError):
            self.app.crew.call("invalid", "list_crew", {})
        with self.assertRaises(ValueError):
            self.call("dispatch_task", **{**self.data, "worker":0})
        with self.assertRaises(ValueError):
            self.call("dispatch_task", **{**self.data, "depends":["unknown"]})
        self.call("dispatch_task", **self.data)
        with self.assertRaises(ValueError):
            self.call("dispatch_task", **{**self.data, "worker":3})
        cfg = self.store.get()["config"]
        cfg["spaces"][0]["workers"][2]["enabled"] = False
        self.store.put(cfg,1)
        with self.assertRaises(ValueError):
            self.call("dispatch_task", **{**self.data,"key":"disabled","worker":2})

    def test_change_before_launch_and_disconnection(self):
        first = self.call("dispatch_task", **self.data)
        second = self.call("dispatch_task", **{**self.data,"worker":2,"key":"second"})
        self.assertEqual(second["status"], "blocked")
        self.core.rows.pop()
        self.app.crew.tick()
        self.assertEqual(self.store.mission(first["id"])["status"], "uncertain")
        cfg = self.store.get()["config"]
        cfg["spaces"][0]["workers"][2]["instructions"] = "New context"
        self.store.put(cfg,1)
        self.app.crew.cancel(self.store.mission(first["id"]))
        self.app.crew.tick()
        self.assertEqual(self.store.mission(second["id"])["status"], "failed")
        self.assertEqual(len(self.launches),1)

    def test_registered_worker_receipt_and_permissions(self):
        first=self.call("dispatch_task",**self.data)
        directory=self.app.crew.folder(first["id"])
        capability=json.loads((directory/"bridge.json").read_text())["token"]
        with self.assertRaises(ValueError):
            self.app.crew.call(capability,"dispatch_task",self.data)
        with self.assertRaises(ValueError):
            self.call("dispatch_task",**self.data,workspace="somewhere-else")
        (directory/"started").write_text("{}")
        self.core.rows[-1]["status"]="working"
        self.app.crew.tick()
        self.app.crew.call(capability,"report_result",{"summary":"Read the fixture","changes":"None",
                           "tests":"Unit test exercised","blockers":"None","outcome":"delivered"})
        self.app.crew.tick()
        self.assertEqual(self.store.mission(first["id"])["status"],"running")
        (directory/"pending").rename(directory/"result")
        self.core.rows[-1]["status"]="done"
        self.app.crew.tick()
        self.assertEqual(self.store.mission(first["id"])["status"],"review")
        self.call("accept_result",id=first["id"])
        self.call("finish_request",report="Reviewed result")
        with self.assertRaises(ValueError):
            self.app.crew.call(capability,"report_result",{})

    def test_mcp_stdio_http(self):
        http=ThreadingHTTPServer(("127.0.0.1",0),None)
        http.RequestHandlerClass=handler_for(self.app,http.server_port)
        thread=threading.Thread(target=http.serve_forever,daemon=True)
        thread.start()
        try:
            cfg=self.path/"mcp.json"
            cfg.write_text(json.dumps({"url":f"http://127.0.0.1:{http.server_port}/api/crew","token":self.token}))
            self.app.crew.port=http.server_port
            def mcp_call(action,args,config=cfg,failed=False):
                message={"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":action,"arguments":args}}
                result=subprocess.run([sys.executable,str(HERE/"crew_bridge.py"),str(config)],
                                      input=json.dumps(message)+"\n",text=True,capture_output=True,check=True)
                reply=json.loads(result.stdout)["result"]
                self.assertEqual(reply["isError"],failed,reply)
                return json.loads(reply["content"][0]["text"])
            self.assertEqual(mcp_call("list_crew",{})[0]["id"],1)
            task=mcp_call("dispatch_task",self.data)
            self.assertEqual(task["status"],"approval")
            self.assertEqual(mcp_call("dispatch_task",self.data)["id"],task["id"])
            self.assertEqual(self.launches,[])
            self.app.crew.tick()
            self.assertEqual(self.launches,[])
            mcp_call("finish_request",{"report":"premature"},failed=True)
            self.approve(task)
            self.assertEqual(len(self.launches),1)
            folder=self.app.crew.folder(task["id"])
            worker_cfg=folder/"bridge.json"
            (folder/"started").write_text("{}")
            self.core.rows[-1]["status"]="working"
            self.app.crew.tick()
            mcp_call("dispatch_task",self.data,worker_cfg,failed=True)
            mcp_call("accept_result",{"id":task["id"]},worker_cfg,failed=True)
            report={"summary":"Done","changes":"None","tests":"Passed","blockers":"","outcome":"delivered"}
            self.assertTrue(mcp_call("report_result",report,worker_cfg)["recorded"])
            (folder/"pending").rename(folder/"result")
            self.core.rows[-1]["status"]="done"
            self.app.crew.tick()
            self.assertEqual(mcp_call("get_task_result",{"id":task["id"]})["status"],"review")
            self.assertEqual(mcp_call("accept_result",{"id":task["id"]})["status"],"completed")
            self.assertEqual(mcp_call("finish_request",{"report":"Reviewed"})["status"],"completed")
            self.app.session({**self.scope,"action":"send","prompt":"Clarify the next step"})
            mcp_call("request_input",{"question":"Stale turn?"},failed=True)
            self.register_turn()
            cfg.write_text(json.dumps({"url":f"http://127.0.0.1:{http.server_port}/api/crew","token":self.token}))
            self.assertEqual(mcp_call("request_input",{"question":"Which scope?"})["status"],"needs_input")
            mcp_call("dispatch_task",self.data,failed=True)
            self.app.session({**self.scope,"action":"send","prompt":"Scope confirmed"})
            self.assertEqual(mcp_call("request_owner_approval",{"question":"Approve proposed action?"})["status"],"approval")
            mcp_call("dispatch_task",self.data,failed=True)
            self.assertEqual(len(self.launches),1)
        finally:
            http.shutdown()
            http.server_close()
            thread.join()

    def test_custom_role_and_default_model(self):
        cfg=self.store.get()["config"]
        cfg["spaces"][0]["defaultModel"]="workspace-model"
        member=cfg["spaces"][0]["workers"][1]
        member.update(role="../../custom",instructions="Inspect a fixture")
        self.store.put(cfg,1)
        task=self.call("dispatch_task",**self.data)
        snapshot=json.loads((self.app.crew.folder(task["id"])/"input.json").read_text())
        self.assertEqual(snapshot["member"]["model"],"workspace-model")
        self.assertEqual(snapshot["member"]["role"],"../../custom")
        member.update(instructions="New instructions")
        self.store.put(cfg,2)
        self.assertEqual(snapshot["member"]["instructions"],"Inspect a fixture")
        self.assertEqual(self.call("list_crew")[0]["instructions"],"New instructions")

    def test_explicit_retry_has_a_bound_and_stable_key(self):
        task=self.call("dispatch_task",**self.data)
        for attempt in (1,2,3):
            folder=self.app.crew.attempt_folder(task,attempt)
            (folder/"result").write_text(json.dumps({"status":"failed","note":"Provider unavailable"}))
            self.app.crew.tick()
            if attempt<3:
                args={"id":task["id"],"key":str(attempt)}
                self.assertEqual(self.call("retry_task",**args)["attempt"],attempt+1)
                self.assertEqual(self.call("retry_task",**args)["attempt"],attempt+1)
        with self.assertRaises(ValueError):
            self.call("retry_task",id=task["id"],key="extra")
        self.assertEqual(len(self.launches),3)
