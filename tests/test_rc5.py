import base64, os, sqlite3, tempfile, time, unittest
from pathlib import Path
from backend.server import App, Invalid, validate
from backend.core import CoreError
from backend.store import Store
from test_backend import Fake,config

class RC5Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        self.store=Store(self.path/"db")
        c=config(self.path);w=c["spaces"][0];w["id"]="personal";w["allowed"]=["claude","codex","opencode"];w["defaultRuntime"]="claude";w["defaultModel"]="claude-default";w["workers"][0]["model"]="claude-custom"
        self.store.put(validate(c),0)
        self.core=Fake(self.path);self.app=App(self.store,self.core,True);self.addCleanup(self.app.attachments.close_all)
        self.q={"workspace":"personal","repo":"repo","worker":0}
    def session(self,action,**kw):return self.app.session({**self.q,"action":action,**kw})
    def terminal(self,action,**kw):return self.app.terminal({**self.q,"conversation":"t1","action":action,**kw})
    def test_override_and_persist(self):
        seen=[]
        def launch(*args):
            seen.append(args[3]);return "t1"
        self.core.launch=launch
        self.session("new",runtime="codex",model="test-model")
        self.assertEqual(seen[0]["runtime"],"codex");self.assertEqual(seen[0]["model"],"test-model")
        row=Store(self.store.path).conversations(("personal","repo",0))[0]
        self.assertEqual((row["runtime"],row["model"]),("codex","test-model"))
        self.assertEqual(self.store.get()["config"]["spaces"][0]["workers"][0]["runtime"],"claude")
    def test_model_not_carried_between_providers(self):
        seen=[]
        self.core.launch=lambda *args:seen.append(args[3]) or "t1"
        self.session("new",runtime="opencode")
        self.assertEqual(seen[0]["model"],"")
    def test_office_rejects_override(self):
        c=config(self.path);self.store.put(validate(c),1)
        with self.assertRaises(Invalid):self.app.session({"workspace":"office","repo":"repo","worker":0,"action":"new","runtime":"codex"})
    def test_legacy_unknown_model(self):
        self.session("bind",address="t1")
        with sqlite3.connect(self.store.path) as db:
            db.execute("ALTER TABLE conversations DROP COLUMN runtime");db.execute("ALTER TABLE conversations DROP COLUMN model")
        reloaded=Store(self.store.path)
        row=reloaded.conversations(("personal","repo",0))[0]
        self.assertIsNone(row["runtime"]);self.assertIsNone(row["model"])
        self.assertTrue(reloaded.owns(("personal","repo",0),"t1"))
    def test_invalid_runtime_and_model(self):
        for args in ({"runtime":[]},{"runtime":"bash"},{"model":"--bad"},{"model":"a\nb"}):
            with self.assertRaises(Invalid):self.session("new",**args)
    def test_real_pty_roundtrip_and_detachment(self):
        # Stand-in for hc attach, using a real controlling PTY in raw mode.
        fixture=self.path/"fake-hc"
        fixture.write_text("#!/usr/bin/env python3\nimport os,sys,tty\nassert sys.argv[1:]==['attach','t1']\nassert os.isatty(0)\ntty.setraw(0)\nos.write(1,b'READY\\x1b[31m')\nwhile True:\n b=os.read(0,1024)\n if not b:break\n os.write(1,b'RECV:'+b)\n")
        fixture.chmod(0o700);self.core.binary=str(fixture)
        self.session("bind",address="t1")
        token=self.terminal("open")["token"]
        def collect(needle):
            buf=b"";end=time.monotonic()+4
            while time.monotonic()<end:
                buf+=base64.b64decode(self.terminal("read",token=token)["data"])
                if needle in buf:return buf
                time.sleep(.04)
            self.fail(repr(buf))
        self.assertIn(b"READY",collect(b"READY"))
        with self.assertRaises(CoreError):self.terminal("open")
        with self.assertRaises(Invalid):self.terminal("input",token=token,data="x",worker=1)
        with self.assertRaises(Invalid):self.session("send",conversation="t1",prompt="hello")
        self.terminal("input",token=token,data="abc\x1b[B\r")
        self.assertIn(b"RECV:abc\x1b[B\r",collect(b"RECV:abc\x1b[B\r"))
        self.terminal("close",token=token)
        self.assertFalse(self.app.attachments.active("t1"))
        self.assertIsNotNone(self.store.binding(("personal","repo",0)))
        self.assertEqual(self.core.rows[0]["address"],"t1")
    def test_execution_disabled(self):
        self.session("bind",address="t1");self.app.enabled=False
        with self.assertRaises(Invalid):self.terminal("open")
