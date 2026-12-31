"""Disposable fixture: managed Codex/OpenCode plus legacy Herdr Office."""
import sys,tempfile
from pathlib import Path
from http.server import ThreadingHTTPServer
sys.path.insert(0,str(Path.cwd()))
sys.path.insert(0,str(Path.cwd()/"tests"))
from backend.server import App,handler_for,validate
from backend.store import Store
from test_backend import Fake,config
from test_runtimes import Adapter
from backend.runtimes import Registry

with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    store=Store(root/"db")
    c=config(root/"office")
    c["defaultId"]="office"
    for name,runtime in (("personal","codex"),("freelance","opencode")):
        w=config(root/name)["spaces"][0]
        w.update(id=name,name=name.title(),allowed=[runtime],defaultRuntime=runtime)
        for a in w["workers"]:a["runtime"]=runtime
        c["spaces"].append(w)
    for w in c["spaces"]:
        Path(w["repositories"][0]["path"]).mkdir()
        w["activeRepo"]="repo"
    store.put(validate(c),0)
    app=App(store,Fake(root/"office"),True)
    app.crew.port=18785
    app.crew.adapters=Registry()
    class BrowserAdapter(Adapter):
        def probe(self):
            return {"id":self.id,"captain":True,"worker":True,"installed":True,"version":"fixture","reason":"Fixture"}
    for runtime in ("claude","codex","opencode"):
        app.crew.adapters.register(BrowserAdapter(runtime))
    store.bind(("office","repo",0),"t1","Interactive")
    for name,runtime in (("personal","codex"),("freelance","opencode")):
        addr=app.session({"action":"new","workspace":name,"repo":"repo","worker":0})["address"]
        store.event(addr,"fixture",None,runtime,"started","start","")
        store.event(addr,"fixture",None,runtime,"message","message",name+" fixture response")
        store.event(addr,"fixture",None,runtime,"completed","completed","")
    server=ThreadingHTTPServer(("127.0.0.1",18785),handler_for(app,18785))
    server.serve_forever()
