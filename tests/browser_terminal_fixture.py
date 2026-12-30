import sys,tempfile
from pathlib import Path
from http.server import ThreadingHTTPServer
sys.path.insert(0,str(Path.cwd()))
sys.path.insert(0,str(Path.cwd()/"tests"))
from backend.server import App,handler_for,validate
from backend.store import Store
from test_backend import Fake,config
with tempfile.TemporaryDirectory() as d:
 root=Path(d);store=Store(root/"db");c=config(root);w=c["spaces"][0];w["activeRepo"]="repo";w["workers"][0]["name"]="Luffy";c["defaultId"]="office";store.put(validate(c),0)
 class Fixture(Fake):
  def __init__(self,p):
   super().__init__(p);self.rows[0].update(address="t42",status="blocked");self.choice=False
  def keys(self,a,key):
   super().keys(a,key)
   if key=="down":self.choice=True
   if key=="enter" and self.choice:self.rows[0]["status"]="idle"
  def read(self,a):
   if self.rows[0]["status"]=="idle":return "Ready for your instructions"
   return "Trust this folder?\n"+("  No, exit\n❯ Yes, I trust this folder" if self.choice else "❯ No, exit\n  Yes, I trust this folder")
 f=Fixture(root);app=App(store,f,True);store.bind(("office","repo",0),"t42","Test")
 server=ThreadingHTTPServer(("127.0.0.1",18784),handler_for(app,18784));server.serve_forever()
