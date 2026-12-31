"""Disposable v1.2 UI fixture; fake runtimes, no provider calls."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from http.server import ThreadingHTTPServer
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path.cwd()))
sys.path.insert(0,str(Path.cwd()/"tests"))
from backend import adapter_sdk
from backend.server import App,handler_for,validate
from backend.store import Store
from backend.runtimes import Registry, Event
from test_backend import Fake,config

class FixtureAdapter:
    def __init__(self,name): self.id=name
    def probe(self):
        return dict(id=self.id,installed=True,captain=True,worker=True,structured=True,tools=True,
                    isolation=True,cancellation=True,version="fixture",reason="Browser fixture")
    def start(self,request):return request
    def send(self,handle,message): pass
    def events(self,handle):
        yield Event("message",hashlib.sha256(handle.prompt.partition("\n")[2].encode()).hexdigest(),"ack")
        yield Event("completed")
    def close(self,handle):pass
    cancel=close

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory);repo=root/"repo";repo.mkdir()
        store=Store(root/"data"/"db")
        cfg=config(repo);w=cfg["spaces"][0];w.update(allowed=["claude","codex","opencode"],activeRepo="repo")
        store.put(validate(cfg),0)
        registry=Registry()
        for name in w["allowed"]:registry.register(FixtureAdapter(name))
        with patch.object(adapter_sdk,"RUNTIMES",registry):
            app=App(store,Fake(repo),True);app.crew.port=18786
            addr=app.session(dict(workspace="office",repo="repo",worker=0,action="new"))["address"]
            app.crew.managed.send=Mock()
            app.session(dict(workspace="office",repo="repo",worker=0,conversation=addr,action="send",prompt="Fixture handover"))
            # Caller-provided disposable file; never print the Owner token.
            Path(sys.argv[1]).write_text(app.owner_token)
            server=ThreadingHTTPServer(("127.0.0.1",18786),handler_for(app,18786))
            server.serve_forever()
