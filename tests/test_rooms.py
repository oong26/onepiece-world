import tempfile,unittest
from pathlib import Path
from backend.core import CoreError
from backend.server import App,validate
from backend.store import Store
from test_backend import config,Fake
class RoomTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.store=Store(self.root/"db")
        c=config(self.root);w=c["spaces"][0]
        second=config(self.root)["spaces"][0];second.update(id="personal",name="Personal")
        c["spaces"].append(second);self.store.put(validate(c),0)
        self.core=Fake(self.root);self.app=App(self.store,self.core,True)
        self.store.bind(("office","repo",0),"t1","First")
        self.store.bind(("personal","repo",2),"t2","Second")
    def test_groups_from_single_snapshot(self):
        n=[];self.core.rows.append({"address":"t2","cwd":str(self.root),"labels":{},"status":"working","program":"claude"})
        self.core.list=lambda:(n.append(1) or self.core.rows)
        d=self.app.rooms()
        self.assertEqual(len(n),1)
        self.assertEqual(d["rooms"]["office"][0]["address"],"t1")
        self.assertEqual(d["rooms"]["personal"][0]["status"],"working")
        self.assertEqual(d["rooms"]["personal"][0]["worker"],2)
    def test_closed_and_directory_mismatch(self):
        d=self.app.rooms();self.assertEqual(d["rooms"]["personal"][0]["status"],"closed")
        self.core.rows[0]["cwd"]="/elsewhere"
        self.assertEqual(self.app.rooms()["rooms"]["office"][0]["status"],"directory changed")
    def test_archived_room_hidden(self):
        c=self.store.get()["config"];c["spaces"][0]["archived"]=True;self.store.put(c,1)
        self.assertNotIn("office",self.app.rooms()["rooms"])
        self.assertTrue(self.store.owns(("office","repo",0),"t1"))
    def test_unknown_core_not_reported_closed(self):
        def fail():raise CoreError("unavailable")
        self.core.list=fail
        d=self.app.rooms();self.assertEqual(d["rooms"]["office"][0]["status"],"unknown")
        self.assertTrue(d["warning"])
