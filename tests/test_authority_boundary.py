"""Exercise the real local HTTP boundary with disposable stores and fake runtimes."""
from http.server import ThreadingHTTPServer
import json
import os
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import test_handover as fixture
from backend.adapter_sdk import Catalog
from backend.runtimes import Claude, RunRequest, sandbox_profile
from backend.server import handler_for
from backend.store import Store


class Authority(unittest.TestCase):
    def setUp(self):
        case = fixture.Transfers()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.f = case
        server = ThreadingHTTPServer(("127.0.0.1", 0), None)
        port = server.server_port
        self.origin = "http://127.0.0.1:" + str(port)
        server.RequestHandlerClass = handler_for(case.app, port)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval":.02})
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    def post(self, q, token=None, path="missions"):
        headers = {"Origin":self.origin, "X-OPW-Client":"1", "Content-Type":"application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        req = Request(self.origin+"/api/"+path, json.dumps(q).encode(), headers)
        try:
            with urlopen(req, timeout=4) as response:
                return response.status, json.load(response)
        except HTTPError as exc:
            with exc:
                return exc.code, json.load(exc)

    def test_owner_decision_and_catalog(self):
        f = self.f
        decision = f.crew.call("source","request_owner_approval",{"question":"Proceed?"})
        q = dict(f.q,action="approve",decision=decision["id"])
        register = dict(action="register",trusted=True,manifest=fixture.MANIFEST)
        for token in (None, "source", "wrong"):
            self.assertEqual(self.post(q,token)[0],403)
            self.assertEqual(self.post(register,token,"runtimes")[0],403)
        self.assertEqual(f.store.mission(q["id"])["status"],"approval")
        self.assertEqual(self.post(q,f.app.owner_token)[0],200)
        f.crew.adapters = Catalog(f.store)
        self.assertEqual(self.post(register,f.app.owner_token,"runtimes")[0],200)

    def test_stale_cancel_after_transfer(self):
        f = self.f
        auth = f.app.owner_token
        q = dict(f.q, action="handover_preview")
        self.assertEqual(self.post(q,"source")[0],403)
        status,preview = self.post(q,auth)
        self.assertEqual(status,200)
        q.update(action="handover_confirm",confirm=True,ticket=preview["ticket"])
        self.assertEqual(self.post(q)[0],403)
        self.assertEqual(self.post(q,auth)[1]["epoch"],2)
        current = f.store.mission(q["id"])
        audit = f.crew.rows("SELECT * FROM captain_audit")
        q = dict(f.q,action="cancel")
        with patch.object(f.crew.managed,"cancel") as stop:
            for epoch in (1,True,None):
                self.assertEqual(self.post(dict(q,epoch=epoch),auth)[0],400)
            with self.assertRaises(ValueError):
                f.crew.cancel(f.root)
            stop.assert_not_called()
            self.assertEqual(f.store.mission(q["id"]),current)
            self.assertEqual(audit,f.crew.rows("SELECT * FROM captain_audit"))
            self.assertEqual(self.post(dict(q,epoch=2),auth)[0],400)
            self.assertEqual(self.post(dict(q,epoch=2,source=current["address"]),auth)[0],200)
            stop.assert_called_once_with(current["address"],q["id"])

    def test_other_mission_and_legacy_session(self):
        f = self.f
        child = f.crew.call("source","dispatch_task",f.task)
        addr = f.app.session(dict(f.scope,action="new"))["address"]
        f.app.session(dict(f.scope,action="send",conversation=addr,prompt="Second mission"))
        f.grant(addr,"other")
        with self.assertRaises(ValueError):
            f.crew.call("other","cancel_task",{"id":child["id"]})
        with f.store.db() as db:
            db.execute("DELETE FROM managed_sessions WHERE address=?",(f.addr,))
        with self.assertRaises(ValueError):
            f.crew.call("source","cancel_task",{"id":child["id"]})
        with self.assertRaises(ValueError):
            f.crew.cancel(f.store.mission(child["id"]))
        self.assertEqual(f.store.mission(child["id"])["status"],"approval")

    def test_cancel_racing_preparation(self):
        f = self.f
        q = f.preview()
        started, release = threading.Event(), threading.Event()
        def wait(*_):
            started.set()
            release.wait(4)
        results = []
        with patch("backend.handover.prepare",side_effect=wait), patch.object(f.crew.managed,"cancel") as stop:
            thread = threading.Thread(target=lambda:results.append(f.app.mission(q)))
            thread.start()
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(self.post(dict(f.q,action="cancel"),f.app.owner_token)[0],400)
                stop.assert_not_called()
            finally:
                release.set()
                thread.join(5)
        self.assertEqual(results[0]["epoch"],2)

    def test_suspended_and_wrong_grant(self):
        f = self.f
        child = f.crew.call("source","dispatch_task",f.task)
        args = {"id":child["id"]}
        q = f.preview()
        def attempt(*_):
            with self.assertRaises(ValueError):
                f.crew.call("source","cancel_task",args)
            with self.assertRaises(ValueError):
                f.crew.cancel(f.store.mission(child["id"]))
        with patch("backend.handover.prepare",side_effect=attempt):
            addr = f.app.mission(q)["address"]
        f.grant(addr,"current")
        with f.store.db() as db:
            db.execute("UPDATE captain_sessions SET grant_mission='other' WHERE address=?",(addr,))
        with self.assertRaises(ValueError):
            f.crew.call("current","cancel_task",args)
        self.assertEqual(f.store.mission(child["id"])["status"],"approval")

    def test_existing_v2_retains_only_audit(self):
        f = self.f
        f.preview()
        with f.store.db() as db:
            db.execute("DROP TRIGGER forget_transfer")
            db.execute("""CREATE TRIGGER forget_transfer AFTER DELETE ON missions BEGIN
                DELETE FROM transfers WHERE mission=old.id;
                DELETE FROM captain_audit WHERE mission=old.id; END""")
        with Store(f.store.path).db() as db:
            db.execute("DELETE FROM missions WHERE id=?",(f.root["id"],))
            self.assertFalse(db.execute("SELECT * FROM transfers").fetchall())
            self.assertTrue(db.execute("SELECT * FROM captain_audit").fetchall())
            self.assertEqual([row[1] for row in db.execute("PRAGMA table_info(captain_audit)")],
                             ["seq","mission","address","epoch","action","created"])

    def test_runtime_limits(self):
        root = self.f.path
        scratch = root/"private"/"scratch"
        with patch.dict(os.environ,OPW_OWNER_TOKEN="secret",AWS_SECRET_ACCESS_KEY="secret",
                        OPENAI_API_KEY="foreign",ANTHROPIC_API_KEY="allowed"):
            env = Claude().environment(scratch)
        self.assertEqual(env["ANTHROPIC_API_KEY"],"allowed")
        self.assertFalse({"OPW_OWNER_TOKEN","AWS_SECRET_ACCESS_KEY","OPENAI_API_KEY"} & env.keys())
        profile = sandbox_profile(RunRequest(root/"repo",scratch,"","",worker=True,private=root/"private"))
        for marker in (".ssh",".aws","network-inbound","agents|codex","deny file-read-data"):
            self.assertIn(marker,profile)
