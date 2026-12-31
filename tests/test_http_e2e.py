"""Real HTTP server + real subprocess invocation of an isolated fake hc."""
import base64,os,tempfile,threading,json,unittest,urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer
from backend.core import Core
from backend.server import App,handler_for
from backend.store import Store
from test_backend import config
class E2E(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);fixture=root/"hc";trace=root/"calls"
            fixture.write_text("#!/usr/bin/env python3\nimport sys,json\nfrom pathlib import Path\na=sys.argv[1:]\np=Path("+repr(str(trace))+")\nwith p.open('a') as f:f.write(json.dumps(a)+'\\n')\nif a[0]=='ls':print(json.dumps([{'address':'t42','cwd':"+repr(str(root))+",'status':'idle','app':'claude'}]))\nelif a[0]=='run':print(json.dumps({'address':'t42'}))\nelif a[0]=='read':print('mock terminal screen')\nelif a[0] in ('send','keys'):print('sent')\nelse:sys.exit(1)\n")
            fixture.chmod(0o700)
            store=Store(root/"world.sqlite3");app=App(store,Core(str(fixture)),True)
            server=ThreadingHTTPServer(("127.0.0.1",0),None);port=server.server_address[1];server.RequestHandlerClass=handler_for(app,port)
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start();origin=f"http://127.0.0.1:{port}"
            def api(route,body=None):
                headers={"X-OPW-Client":"1"}
                if body is not None:headers.update({"Authorization":"Bearer "+app.owner_token,"Origin":origin,"Content-Type":"application/json"})
                req=urllib.request.Request(origin+"/api/"+route,headers=headers,data=json.dumps(body).encode() if body is not None else None)
                with urllib.request.urlopen(req) as res:return json.load(res)
            try:
                self.assertIsNone(api("state")["config"])
                self.assertEqual(api("state",{"revision":0,"config":config(root)})["revision"],1)
                q={"workspace":"office","repo":"repo","worker":0}
                self.assertEqual(api("session",{**q,"action":"launch","managed":False})["address"],"t42")
                output=api("session",{**q,"action":"read"})
                self.assertIn("mock terminal screen",output["output"])
                api("session",{**q,"action":"key","conversation":"t42","key":"down"})
                data=base64.b64encode(b"x"*5_000_000).decode()
                result=api("session",{**q,"action":"send","conversation":"t42","prompt":"Read file",
                                      "files":[{"name":"sample.txt","data":data}]})
                self.assertEqual(Path(result["attachments"][0]["path"]).stat().st_size,5_000_000)
                m=api("missions",{**q,"action":"create","title":"Review","prompt":"Check tests"})
                api("missions",{"action":"dispatch","id":m["id"]})
                self.assertEqual(api("missions?workspace=office")[0]["status"],"sent")
                self.assertEqual(Store(root/"world.sqlite3").binding(("office","repo",0)),"t42")
                cmds=[json.loads(line) for line in trace.read_text().splitlines()]
                self.assertIn(["keys","t42","down"],cmds)
                self.assertTrue(any(a[0]=="send" and "Check tests" in a[-1] for a in cmds))
                with urllib.request.urlopen(origin) as res:self.assertIn(b"ONEPIECE",res.read())
            finally: server.shutdown();server.server_close();t.join()
