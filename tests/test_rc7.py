import argparse, base64, os, subprocess, tempfile, unittest
from pathlib import Path
from backend.server import App, Invalid, port_number
from backend.core import CoreError
from backend.git_tools import inspect_git, create_worktree
from backend.store import Store
from test_backend import config, Fake

def git(path,*args):
    return subprocess.check_output(["git","-C",str(path),*args],stderr=subprocess.DEVNULL,text=True).strip()

class RC7(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.repo=self.root/"project";self.repo.mkdir()
        self.store=Store(self.root/"data"/"world.sqlite3");self.store.put(config(self.repo),0)
        self.core=Fake(self.repo);self.app=App(self.store,self.core,True)
        self.q={"workspace":"office","repo":"repo","worker":0}
        self.app.session({**self.q,"action":"bind","address":"t1"})
    def test_disable_keeps_conversation_and_history_reference(self):
        c=config(self.repo);c["spaces"][0]["workers"][0]["enabled"]=False;self.store.put(c,1)
        self.assertTrue(self.store.owns(("office","repo",0),"t1"))
        self.assertFalse(self.app.rooms()["rooms"]["office"][0]["enabled"])
        with self.assertRaises(Invalid):self.app.session({**self.q,"action":"send","prompt":"test"})
        c["spaces"][0]["workers"][0]["enabled"]=True;self.store.put(c,2)
        self.assertEqual(self.app.session({**self.q,"action":"list"})["active"],"t1")
    def test_attachment_stored_and_sent_as_path(self):
        data=base64.b64encode(b"hello").decode()
        r=self.app.session({**self.q,"action":"send","conversation":"t1","prompt":"Read this","files":[{"name":"notes.txt","data":data}]})
        p=Path(r["attachments"][0]["path"])
        self.assertEqual(p.read_bytes(),b"hello");self.assertEqual(p.stat().st_mode&0o777,0o600)
        self.assertIn(str(p), self.core.sent[-1][1])
        self.assertTrue(self.store.path.parent.resolve() in p.resolve().parents)
    def test_attachment_invalid_or_wrong_session_denied(self):
        for file in [{"name":"../bad","data":"YQ=="},{"name":"a.txt","data":"???"},{"name":"a.txt","data":base64.b64encode(b"x"*5000001).decode()}]:
            with self.assertRaises(CoreError):self.app.session({**self.q,"action":"send","conversation":"t1","prompt":"Read","files":[file]})
        with self.assertRaises(Invalid):self.app.session({**self.q,"action":"send","conversation":"t2","prompt":"Read","files":[{"name":"a","data":"YQ=="}]})
        self.assertFalse(self.core.sent)
    def test_git_worktree_and_changes(self):
        git(self.repo,"init","-b","main");git(self.repo,"config","user.name","Test");git(self.repo,"config","user.email","test@example.invalid")
        f=self.repo/"with spaces.txt";f.write_text("a\n");git(self.repo,"add",".");git(self.repo,"commit","-m","init")
        f.write_text("b\n");git(self.repo,"add",".");f.write_text("c\n")
        (self.repo/"other.txt").write_text("new\n")
        g=inspect_git(self.repo,file="with spaces.txt")
        self.assertEqual(g["branch"],"main");self.assertIn("+b",g["diff"]["staged"]);self.assertIn("+c",g["diff"]["unstaged"])
        self.assertEqual(inspect_git(self.repo,file="other.txt")["diff"]["untracked"],"new\n")
        with self.assertRaises(CoreError):inspect_git(self.repo,selected=str(self.root))
        with self.assertRaises(CoreError):inspect_git(self.repo,file="../data/world.sqlite3")
        wt=create_worktree(self.repo,self.store.path.parent,"opw/test")
        self.assertEqual(inspect_git(self.repo,selected=wt["path"])["branch"],"opw/test")
        self.assertEqual(git(self.repo,"branch","--show-current"),"main");self.assertEqual(f.read_text(),"c\n")
        with self.assertRaises(CoreError):create_worktree(self.repo,self.store.path.parent,"-bad")
    def test_port(self):
        self.assertEqual(port_number("8788"),8788)
        for value in ("abc","-1","0","65536","80"):
            with self.assertRaises(argparse.ArgumentTypeError):port_number(value)
