import tempfile, unittest, json, os, threading, urllib.request, urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer
from backend.core import Core, CoreError, extract_sessions
from backend.store import Store, Conflict
from backend.server import App, Invalid, validate, handler_for
def config(path):
    return {"spaces":[{"id":"office","name":"Office","allowed":["claude"],"defaultRuntime":"claude","repositories":[{"id":"repo","name":"Repo","path":str(path)}],"workers":[{"name":str(i),"role":"Developer","runtime":"claude","instructions":"","enabled":True} for i in range(10)],"persistHistory":True}],"currentId":"office"}
class Fake:
    binary="mock-hc"
    def __init__(self,p):self.path=str(p);self.sent=[];self.key_presses=[];self.rows=[{"address":"t1","cwd":self.path,"labels":{},"status":"idle","program":"claude"}]
    def list(self):return self.rows
    def launch(self,*args):return "t1"
    def send(self,a,text):self.sent.append((a,text))
    def keys(self,a,key):self.key_presses.append((a,key))
    def read(self,a):return "actual mocked terminal text"
    def detect(self):return []
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.dir=Path(self.tmp.name);self.store=Store(self.dir/"db");self.store.put(validate(config(self.dir)),0)
        self.core=Fake(self.dir);self.app=App(self.store,self.core,True)
        self.q={"workspace":"office","repo":"repo","worker":0}
    def session(self,action,**kw):return self.app.session({**self.q,"action":action,**kw})
    def test_auto_dispatch_policy_validation(self):
        cfg=config(self.dir)
        cfg["spaces"][0]["autoDispatch"]="true"
        with self.assertRaises(Invalid):validate(cfg)
        cfg["spaces"][0]["autoDispatch"]=True
        cfg["spaces"][0]["persistHistory"]=False
        with self.assertRaises(Invalid):validate(cfg)
        cfg["spaces"][0]["persistHistory"]=True
        self.assertTrue(validate(cfg)["spaces"][0]["autoDispatch"])
    def test_revision(self):
        self.assertEqual(self.store.get()["revision"],1)
        with self.assertRaises(Conflict):self.store.put(config(self.dir),0)
    def test_bind_send_read(self):
        self.session("bind",address="t1");self.assertEqual(self.session("read")["output"],"actual mocked terminal text")
        self.session("send",prompt="Check tests");self.assertIn("Check tests",self.core.sent[0][1])
    def test_wrong_directory(self):
        self.core.rows[0]["cwd"]="/wrong"
        with self.assertRaises(Invalid):self.session("bind",address="t1")
    def test_duplicate_binding(self):
        self.session("bind",address="t1")
        with self.assertRaises(Conflict):self.session("bind",worker=1,address="t1")
    def test_execution_opt_in(self):
        self.app.enabled=False
        with self.assertRaises(Invalid):self.session("launch")
    def test_policy(self):
        c=config(self.dir);c["spaces"][0]["allowed"]=["codex"]
        with self.assertRaises(Invalid):validate(c)
    def test_mission(self):
        self.session("bind",address="t1")
        id=self.app.mission({**self.q,"action":"create","title":"Review","prompt":"Inspect tests"})["id"]
        self.app.mission({"action":"dispatch","id":id});self.assertEqual(self.store.mission(id)["status"],"sent")
        with self.assertRaises(Invalid):self.app.mission({"action":"dispatch","id":id})
        self.app.mission({"action":"complete","id":id});self.assertEqual(self.store.mission(id)["status"],"completed")
    def test_privacy(self):
        c=config(self.dir);c["spaces"][0]["persistHistory"]=False;self.store.put(c,1)
        with self.assertRaises(Invalid):self.app.mission({**self.q,"action":"create","title":"a","prompt":"b"})
    def test_core_parser_and_argv(self):
        self.assertEqual(extract_sessions({"terminals":[{"id":"t3","cwd":str(self.dir),"agent":{"status":"working","app":"claude"}}]})[0]["status"],"working")
        with self.assertRaises(CoreError):extract_sessions({"unrecognized":[]})
        calls=[]
        def runner(argv):calls.append(argv);return '{"address":"t7"}'
        core=Core("hc",runner)
        self.assertEqual(core.launch("office","repo",0,{"runtime":"codex","model":"some-model"},str(self.dir)),"t7")
        self.assertIn("--no-daemon",calls[0]);self.assertIn("some-model",calls[0])
        with self.assertRaises(CoreError):core.read("-bad")
    def test_http_guard(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),None)
        port=server.server_address[1];server.RequestHandlerClass=handler_for(self.app,port)
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        try:
            url=f"http://127.0.0.1:{port}/api/state"
            with self.assertRaises(urllib.error.HTTPError):urllib.request.urlopen(url)
            req=urllib.request.Request(url,headers={"X-OPW-Client":"1"})
            with urllib.request.urlopen(req) as r:self.assertEqual(json.load(r)["revision"],1)
            count_url=f"http://127.0.0.1:{port}/api/mission-count?workspace=office"
            with urllib.request.urlopen(urllib.request.Request(count_url,headers={"X-OPW-Client":"1"})) as r:
                self.assertEqual(json.load(r),{"pending":0})
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(urllib.request.Request(count_url.replace("office","unknown"),headers={"X-OPW-Client":"1"}))
            req=urllib.request.Request(url,data=b"{}",headers={"X-OPW-Client":"1","Content-Type":"application/json","Origin":"https://evil.example"})
            with self.assertRaises(urllib.error.HTTPError):urllib.request.urlopen(req)
        finally:server.shutdown();server.server_close();t.join()
if __name__=="__main__":unittest.main()
