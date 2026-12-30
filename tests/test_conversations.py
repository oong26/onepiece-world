import tempfile, unittest, sqlite3
from pathlib import Path
from backend.server import App, Invalid, validate
from backend.store import Store, Conflict
from test_backend import config, Fake
class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name);self.store=Store(self.path/"db")
        self.store.put(validate(config(self.path)),0);self.core=Fake(self.path);self.app=App(self.store,self.core,True)
        self.q={"workspace":"office","repo":"repo","worker":0}
    def call(self,action,**kw):return self.app.session({**self.q,"action":action,**kw})
    def test_new_session_preserves_old_and_targets_explicit_conversation(self):
        self.call("bind",address="t1")
        self.core.rows.append({"address":"t2","cwd":str(self.path),"labels":{},"status":"idle","program":"claude"})
        self.core.launch=lambda *a:"t2"
        new=self.call("new",title="Second task")
        self.assertEqual(new["address"],"t2")
        self.assertEqual({x["address"] for x in self.call("list")["items"]},{"t1","t2"})
        self.assertEqual(self.call("list")["active"],"t2")
        self.call("send",conversation="t1",prompt="first")
        self.assertEqual(self.core.sent[-1][0],"t1")
        self.call("resume",address="t1")
        self.assertEqual(self.call("list")["active"],"t1")
        self.call("forget",address="t2")
        self.assertEqual([x["address"] for x in self.call("list")["items"]],["t1"])
        self.assertTrue(any(x["address"]=="t2" for x in self.core.rows))
    def test_cannot_use_other_workers_conversation(self):
        self.call("bind",address="t1")
        with self.assertRaises(Invalid):self.call("read",worker=1,conversation="t1")
        with self.assertRaises(Conflict):self.call("bind",worker=1,address="t1")
        self.call("unbind")
        with self.assertRaises(Conflict):self.call("bind",worker=1,address="t1")
    def test_new_keeps_closed_records(self):
        self.call("bind",address="t1");self.core.rows=[]
        self.assertEqual(self.call("list")["items"][0]["status"],"closed")
        with self.assertRaises(Invalid):self.call("resume",address="t1")
    def test_migration_rc1(self):
        # Simulate old database by removing the added table but keeping existing binding.
        self.call("bind",address="t1")
        with sqlite3.connect(self.store.path) as db:db.execute("DROP TABLE conversations")
        migrated=Store(self.store.path)
        self.assertEqual(migrated.binding(("office","repo",0)),"t1")
        self.assertTrue(migrated.owns(("office","repo",0),"t1"))
        self.assertEqual(migrated.conversations(("office","repo",0))[0]["title"],"Existing conversation")
    def test_project_folder_scope(self):
        data=self.app.folders({"path":""})
        self.assertEqual(data["path"],str(Path.home().resolve()))
        with self.assertRaises(Invalid):self.app.folders({"path":"/"})
    def test_worker_label_restriction(self):
        self.core.rows[0]["labels"]={"opw.worker":"1"}
        with self.assertRaises(Invalid):self.call("bind",address="t1")
