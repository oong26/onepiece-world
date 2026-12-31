import tempfile
import argparse, json, os, re, shutil, sys, secrets, threading
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from .core import Core, CoreError, RUNTIMES, KEYS, address, git_info
from .git_tools import inspect_git, create_worktree
from .files import save_files, attachment_context, MAX_BASE64_LENGTH
from .store import Store, Conflict
from .terminal import Attachments
from .orchestration import Crew, CAPTAIN, fingerprint
from .prompts import task_prompt
ROOT=Path(__file__).resolve().parents[1]
MAX_BODY=2_000_000
# Session requests also carry Base64 attachments and per-file padding.
MAX_SESSION_BODY=MAX_BODY+MAX_BASE64_LENGTH
ID=re.compile(r"^[A-Za-z0-9_-]{1,100}$")
class Invalid(ValueError): pass

def require(ok,msg):
    if not ok:raise Invalid(msg)
def ident(x):require(isinstance(x,str) and ID.fullmatch(x),"Invalid ID");return x
def text(x,n,required=False):
    require(isinstance(x,str) and len(x)<=n and (not required or bool(x.strip())) and "\x00" not in x,"Invalid text field");return x
def validate(config, runtimes=RUNTIMES):
    require(isinstance(config,dict) and isinstance(config.get("spaces"),list) and len(config["spaces"])<=100,"Invalid workspace list")
    ids=set()
    for w in config["spaces"]:
        require(isinstance(w,dict),"Invalid workspace")
        i=ident(w.get("id"));require(i not in ids,"Duplicate workspace ID");ids.add(i)
        text(w.get("name"),80,True)
        require(type(w.get("autoDispatch",False)) is bool,"Invalid automated dispatch policy")
        require(not w.get("autoDispatch") or w.get("persistHistory") is True,"Automated dispatch requires workspace history")
        allowed=w.get("allowed")
        require(isinstance(allowed,list) and len(allowed)>0 and all(isinstance(x,str) and x in runtimes for x in allowed),"Invalid runtime policy")
        require(w.get("defaultRuntime") in allowed,"Invalid default runtime")
        text(w.get("defaultModel",""),200)
        repos=w.get("repositories")
        require(isinstance(repos,list) and len(repos)<=200,"Invalid repositories")
        ri=set()
        for r in repos:
            require(isinstance(r,dict),"Invalid repository")
            rid=ident(r.get("id"));require(rid not in ri,"Duplicate repository");ri.add(rid)
            text(r.get("name"),200,True)
            require(Path(text(r.get("path"),4096,True)).is_absolute(),"Repository path must be absolute")
        workers=w.get("workers")
        require(isinstance(workers,list) and len(workers)==10,"Expected ten workers")
        for a in workers:
            require(isinstance(a,dict) and a.get("runtime") in allowed,"Worker runtime not allowed")
            text(a.get("name"),100,True);text(a.get("role"),200,True)
            require(type(a.get("enabled",True)) is bool,"Invalid crew eligibility")
            text(a.get("skill",""),12000);text(a.get("instructions",""),12000);text(a.get("model",""),200)
    return config

def launch_options(w,a,q):
    runtime=q.get("runtime",a["runtime"])
    require(isinstance(runtime,str) and runtime in w["allowed"],"Runtime forbidden in this workspace")
    model=q.get("model",a.get("model","") if runtime==a["runtime"] else (w.get("defaultModel","") if runtime==w["defaultRuntime"] else ""))
    model=text(model,200).strip()
    require(not model.startswith("-") and not any(ord(c)<32 or ord(c)==127 for c in model),"Invalid model ID")
    return {**a,"runtime":runtime,"model":model}

def detected_runtime(row):
    name=str(row.get("program","")).lower()
    return next((r for r in RUNTIMES if r in name),None)

class App:
    def __init__(self,store,core,enabled=False):
        self.owner_token = secrets.token_urlsafe(32)
        self.store=store;self.core=core;self.enabled=enabled;self.lock=threading.RLock();self.attachments=Attachments();self.crew=Crew(self)
    def workspace(self,id):
        cfg=self.store.get()["config"] or {}
        w=next((x for x in cfg.get("spaces",[]) if x["id"]==id),None)
        require(w is not None,"Workspace not found")
        return w
    def context(self,q,worker=True):
        w=self.workspace(q.get("workspace"));require(not w.get("archived"),"Workspace archived")
        r=next((x for x in w["repositories"] if x["id"]==q.get("repo")),None)
        require(r is not None,"Select a configured repository")
        p=Path(r["path"]).resolve();require(p.is_dir(),"Repository directory does not exist")
        if not worker:return w,r,str(p)
        i=q.get("worker");require(type(i) is int and 0<=i<len(w["workers"]),"Invalid worker")
        a={field:w["workers"][i].get(field,default) for field,default in (
            ("name",""),("role",""),("instructions",""),("skill",""),("runtime",""),("model",""),("enabled",True))}
        require(a["enabled"],"Worker disabled")
        require(a["runtime"] in w["allowed"],"Runtime forbidden")
        if not a.get("model") and a["runtime"]==w["defaultRuntime"]:a["model"]=w.get("defaultModel","")
        return (w["id"],r["id"],i),launch_options(w,a,{}),str(p)
    def live(self,addr,path,key=None):
        if key is not None:
            managed=self.crew.managed.status(addr,path,key)
            if managed:return managed
        rows=self.core.list();row=next((x for x in rows if x["address"]==addr),None)
        require(row is not None,"Session no longer exists")
        require(row.get("cwd") and str(Path(row["cwd"]).resolve())==path,"Session working directory differs or is unavailable; refusing access")
        if key is not None:
            for field,value in zip(("opw.workspace","opw.repo","opw.worker"),key):
                actual=row.get("labels",{}).get(field)
                require(actual is None or str(actual)==str(value),"Terminal label no longer matches the selected conversation")
        return row
    def bound(self,key,path,explicit=None):
        a=explicit or self.store.binding(key);require(a is not None,"Create or select a conversation first")
        require(self.store.owns(key,a),"Conversation belongs to another worker or project")
        self.live(a,path,key);return a
    def execution(self):require(self.enabled,"Execution is off. Restart with scripts/start.sh --enable-exec after reviewing permissions.")
    def rooms(self):
        # One Core snapshot for all rooms. No terminal output or prompts are read here.
        with self.lock:
            config=self.store.get()["config"] or {}
            workspaces={w["id"]:w for w in config.get("spaces",[]) if not w.get("archived")}
            records=self.store.all_conversations()
            warning=""
            try:live={row["address"]:row for row in self.core.list()}
            except CoreError as e:live=None;warning=str(e)
            result={key:[] for key in workspaces}
            tasks={r["address"]:r for r in self.crew.rows("SELECT id,workspace,worker,address,status,title,snapshot FROM missions WHERE kind IS NOT NULL AND address IS NOT NULL ORDER BY created,rowid")}
            for c in records:
                w=workspaces.get(c["workspace"])
                if not w:continue
                r=next((r for r in w["repositories"] if r["id"]==c["repo"]),None)
                i=c["worker"]
                if not r or not 0<=i<len(w["workers"]):continue
                row=live.get(c["address"]) if live is not None else None
                if live is None:status="unknown"
                elif row is None:status="closed"
                else:
                    status=row["status"]
                    if not row.get("cwd") or Path(row["cwd"]).resolve()!=Path(r["path"]).resolve():status="directory changed"
                    for field,value in zip(("opw.workspace","opw.repo","opw.worker"),(c["workspace"],c["repo"],i)):
                        actual=row.get("labels",{}).get(field)
                        if actual is not None and str(actual)!=str(value):status="scope mismatch"
                managed=self.crew.managed.get(c["address"])
                if managed:
                    status="directory changed" if managed["directory"]!=str(Path(r["path"]).resolve()) else (
                        "working" if c["address"] in self.crew.managed.running else "idle")
                    c["managed"]=True
                task=tasks.get(c["address"])
                if task and task["workspace"]==c["workspace"] and task["worker"]==i:
                    c["task"]={k:task[k] for k in ("id","status","title")}
                    if task["snapshot"]:
                        current=w["workers"][i].copy()
                        if not current.get("model") and current["runtime"]==w["defaultRuntime"]:current["model"]=w.get("defaultModel","")
                        c["task"]["changed"]=fingerprint(current)!=task["snapshot"]
                    if status not in ("directory changed","scope mismatch","unknown","closed") or (row and status=="unknown"):
                        if task["status"]=="running":status="working"
                result[c["workspace"]].append({**c,"enabled":w["workers"][i].get("enabled",True),"runtime":c.get("runtime") or (detected_runtime(row) if row else None),"status":status})
            return {"rooms":result,"warning":warning,"execution":self.enabled}
    def folders(self,q):
        # Explicit read-only local folder picker; never traverses outside the
        # resolved home directory. Absolute paths can still be entered manually.
        root=Path.home().resolve()
        raw=q.get("path") or str(root)
        path=Path(text(raw,4096,True)).expanduser().resolve()
        require(path==root or root in path.parents,"Folder browser is limited to your home directory")
        require(path.is_dir(),"Folder does not exist")
        items=[]
        for child in path.iterdir():
            if child.name.startswith(".") or child.is_symlink():continue
            if child.is_dir():items.append({"name":child.name,"path":str(child)})
            if len(items)>=300:break
        return {"path":str(path),"parent":str(path.parent) if path!=root else None,"folders":sorted(items,key=lambda x:x["name"].lower())}
    def session(self,q):
        with self.lock:
            key,a,path=self.context(q);action=q.get("action")
            explicit=q.get("conversation")
            if explicit is not None:explicit=address(explicit);require(self.store.owns(key,explicit),"Conversation belongs to another worker or project")
            if action=="list":
                # A stopped terminal is still a conversation record; never relaunch automatically.
                items=self.store.conversations(key)
                warning=""
                try:live={row["address"]:row for row in self.core.list()}
                except CoreError as e:live=None;warning=str(e)
                for item in items:
                    row=live.get(item["address"]) if live is not None else None
                    if key[2]==CAPTAIN:
                        item["managed"]=bool(self.crew.managed.get(item["address"]))
                        item["dispatcher"]=item["managed"] and item["runtime"] in self.workspace(key[0])["allowed"]
                        if self.crew.session(item["address"]) and not item["managed"]:
                            item["legacy"]=True
                    elif self.crew.rows("SELECT seq FROM runtime_events WHERE address=? LIMIT 1",(item["address"],)):
                        item["structured"]=True
                    if not item["runtime"] and row:item["runtime"]=detected_runtime(row)
                    item["status"]=("unknown" if live is None else "closed") if row is None else (row["status"] if row.get("cwd") and str(Path(row["cwd"]).resolve())==path else "directory changed")
                    if item.get("managed"):
                        saved=self.crew.managed.get(item["address"])
                        if saved["directory"]!=path:item["status"]="directory changed"
                        elif not item["dispatcher"]:item["status"]="forbidden"
                        else:item["status"]=self.crew.managed.status(item["address"],path,key)["status"]
                return {"active":self.store.binding(key),"items":items,"warning":warning}
            if action=="status":
                addr=explicit or self.store.binding(key)
                if not addr:return {"address":None,"status":"unbound"}
                return self.live(addr,path,key)
            if action=="resume":
                addr=address(q.get("address"));require(self.store.owns(key,addr),"Conversation not found")
                self.live(addr,path,key);self.store.bind(key,addr);return {"address":addr}
            if action=="rename":
                addr=address(q.get("address"));self.store.rename(key,addr,text(q.get("title"),100,True));return {"ok":True}
            if action=="forget":
                addr=address(q.get("address"))
                require(not self.crew.rows("SELECT id FROM missions WHERE address=? AND kind IS NOT NULL AND status NOT IN ('completed','failed','canceled')",(addr,)),
                        "Finish or cancel the active assignment before forgetting the session")
                require(addr not in self.crew.managed.running,"Wait for the current turn to finish")
                credential=self.crew.session(addr)
                self.store.forget(key,addr)
                if credential and not self.crew.session(addr):
                    self.crew.folder(credential["token_hash"]).unlink(missing_ok=True)
                return {"ok":True}
            if action=="unbind":self.store.bind(key,None);return {"ok":True}
            if action=="bind":
                addr=address(q.get("address"));row=self.live(addr,path)
                require(not row["labels"].get("opw.workspace") or row["labels"]["opw.workspace"]==key[0],"Session belongs to another workspace")
                require(not row["labels"].get("opw.repo") or row["labels"]["opw.repo"]==key[1],"Session belongs to another repository")
                require(not row["labels"].get("opw.worker") or str(row["labels"]["opw.worker"])==str(key[2]),"Session belongs to another worker")
                self.store.bind(key,addr,runtime=detected_runtime(row));return row
            if action in ("read","events"):
                addr=explicit or self.store.binding(key)
                require(addr and self.store.owns(key,addr),"Conversation not found")
                if self.crew.managed.get(addr) or self.crew.rows("SELECT seq FROM runtime_events WHERE address=? LIMIT 1",(addr,)):
                    if self.crew.managed.get(addr):
                        self.crew.managed.status(addr,path,key)
                    else:
                        require(key[2]!=CAPTAIN,"Invalid structured session")
                    after=q.get("after",0)
                    require(type(after) is int and 0<=after<2**63,"Invalid event cursor")
                    return {"address":addr,"managed":True,"output":"","events":self.store.replay(addr,after)}
                require(action=="read","Structured events unavailable for this conversation")
                self.bound(key,path,addr)
                return {"address":addr,"output":self.core.read(addr)}
            self.execution()
            if action in ("launch","new"):
                title=text(q.get("title") or "New conversation",100,True)
                a=launch_options(self.workspace(key[0]),a,q)
                if key[2]==CAPTAIN and self.crew.port and q.get("managed",True):
                    addr=self.crew.managed.create(key,a,path,title)
                else:
                    require(a["runtime"] in RUNTIMES,"Custom runtime supports managed execution only")
                    addr=self.core.launch(*key,a,path)
                    require(not self.store.owns(key,addr),"Core returned an existing terminal; new conversation was not created")
                    self.store.bind(key,addr,title,a["runtime"],a["model"])
                return {"address":addr,"status":"launched","title":title,"runtime":a["runtime"],"model":a["model"]}
            if action in ("key","answer"):
                require(explicit is not None,"Select an explicit conversation")
                addr=self.bound(key,path,explicit)
                require(not self.crew.managed.get(addr),"Managed Captain uses Dialogue only")
                require(not self.attachments.active(addr),"Detach the live terminal before using dialogue controls")
                if action=="key":
                    press=q.get("key")
                    require(isinstance(press,str) and press in KEYS,"Unsupported terminal key")
                    self.core.keys(addr,press)
                else:
                    require(self.live(addr,path,key)["status"]=="blocked","Text answers are only available for blocked terminals")
                    answer=text(q.get("answer"),1000,True)
                    require(not any(ord(c)<32 or ord(c)==127 for c in answer),"Use a single line without control characters")
                    self.core.send(addr,answer)
                return {"address":addr,"success":True}
            if action=="send":
                addr=self.bound(key,path,explicit);prompt=text(q.get("prompt"),16000,True)
                require(self.live(addr,path,key)["status"]!="blocked","Terminal needs input; use Terminal controls first")
                require(not self.attachments.active(addr),"Detach the live terminal before sending dialogue prompts")
                managed=self.crew.managed.get(addr) if key[2]==CAPTAIN else None
                if managed:a=managed["member"]
                elif key[2]==CAPTAIN and (q.get("orchestrate") or self.crew.session(addr)):
                    raise Invalid("Create a managed Captain conversation to delegate. Legacy sessions remain available for inspection.")
                if key[2]==CAPTAIN and (managed or q.get("orchestrate")):
                    require(self.workspace(key[0]).get("persistHistory"),
                            "Enable workspace history in Workspace settings before sending Captain requests.")
                combined=task_prompt(key,a,prompt)
                files=q.get("files",[])
                folder,items=save_files(self.store.path.parent/"attachments",files)
                combined+=attachment_context(items)
                if len(combined)>16000:
                    if folder:shutil.rmtree(folder)
                    raise Invalid("Combined instructions and attachment references exceed 16000 characters")
                # Keep files on uncertain dispatch: the agent may already have received their paths.
                parent=None
                if key[2]==CAPTAIN and (managed or q.get("orchestrate")):
                    try:
                        require(self.live(addr,path,key)["status"] in ("idle","done"),
                                "Wait for the registered Captain to finish its current turn.")
                        parent=self.crew.request(key,addr,a,prompt)
                    except ValueError as error:
                        if folder:shutil.rmtree(folder)
                        raise Invalid(str(error)) from error
                try:
                    if managed:
                        self.crew.managed.send(addr,parent,combined,prompt,attachments=items)
                    else:self.core.send(addr,combined)
                except Exception:
                    if parent:self.store.transition(parent,self.store.mission(parent)["status"],"uncertain","Owner input delivery unconfirmed.")
                    raise
                return {"address":addr,"success":True,"attachments":items,"output":"Managed turn submitted." if managed else "Input submitted to Herdr.","managed":bool(managed)}
            raise Invalid("Unknown session action")
    def terminal(self,q):
        self.execution()
        # All operations are scoped to an explicit existing conversation. Closing
        # a client is permitted even if the workspace was edited in the meantime.
        addr=address(q.get("conversation"));key=(ident(q.get("workspace")),ident(q.get("repo")),q.get("worker"))
        require(type(key[2]) is int,"Invalid worker")
        action=q.get("action")
        if action=="close":
            self.attachments.close(q.get("token"),addr,key);return {"ok":True}
        with self.lock:
            actual,_,path=self.context(q);require(actual==key,"Scope mismatch")
            require(self.store.owns(key,addr),"Conversation belongs to another worker or project")
            if action=="open":
                self.bound(key,path,addr)
                require(not self.crew.managed.get(addr),"Managed Captain uses Dialogue only")
                cols=q.get("cols",80);rows=q.get("rows",26)
                require(type(cols) is int and 40<=cols<=180 and type(rows) is int and 12<=rows<=60,"Invalid terminal dimensions")
                token=self.attachments.open(self.core.binary,addr,key,cols,rows)
                return {"token":token}
            a=self.attachments.get(q.get("token"),addr,key)
            if action=="read":
                # Revalidate the live directory periodically without launching hc
                # for every rendering poll. Input always revalidates immediately.
                import time
                now=time.monotonic()
                if now-getattr(a,"verified",0)>2 and not a.closed:
                    try:self.bound(key,path,addr);a.verified=now
                    except (Invalid,CoreError):a.close("Session scope changed; attachment ended");raise
                return a.read()
            if action=="input":
                self.bound(key,path,addr)
                data=q.get("data")
                require(isinstance(data,str) and 0<len(data)<=4096,"Invalid terminal input")
                a.write(data.encode("utf-8"));return {"ok":True}
            raise Invalid("Unknown terminal action")
    def mission(self,q):
        if q.get("action") in ("handover_preview","handover_confirm","handover_cancel"):
            from .handover import transfer
            return transfer(self,q)
        with self.lock:
            action=q.get("action")
            if action=="create":
                key,a,p=self.context(q)
                w=self.workspace(key[0]);require(w.get("persistHistory"),"Enable workspace history persistence before saving mission prompts.")
                id=self.store.create_mission(key,text(q.get("title"),150,True),text(q.get("prompt"),16000,True))
                return {"id":id}
            item=self.store.mission(ident(q.get("id")));require(item is not None,"Mission not found")
            require(item["workspace"]==q.get("workspace",item["workspace"]),"Mission outside workspace")
            require(item["repo"]==q.get("repo",item["repo"]),"Mission outside repository")
            if item["kind"]:
                require(action in ("approve","deny","reconcile","cancel"),"Invalid crew action")
                if action in ("approve","reconcile"):self.execution()
                if action=="cancel":return self.crew.cancel(item,q)
                if action in ("approve","deny","reconcile"):
                    return self.crew.decide(item,action,q)
                raise Invalid("Use the registered Captain to review crew assignments")
            if action=="dispatch":
                require(item["status"]=="queued","Only queued mission may be dispatched")
                self.execution();key,a,path=self.context(item);addr=self.bound(key,path)
                require(not self.crew.managed.get(addr),"Use Captain Dialogue to register an owner request")
                require(self.live(addr,path,key)["status"]!="blocked","Terminal needs input; use Terminal controls first")
                require(not self.attachments.active(addr),"Detach the live terminal before dispatching missions")
                self.store.transition(item["id"],"queued","dispatching")
                try:
                    self.core.send(addr,task_prompt(key,a,item["prompt"]))
                except Exception as e:
                    self.store.transition(item["id"],"dispatching","uncertain","Dispatch could not be confirmed; inspect session before any retry.")
                    raise
                self.store.transition(item["id"],"dispatching","sent","Input submitted; completion must be confirmed by Owner.")
            elif action=="complete":
                require(item["status"] in ("sent","uncertain","dispatching"),"Mission not dispatched")
                self.store.transition(item["id"],item["status"],"completed","Owner marked complete.")
            elif action=="cancel":
                require(item["status"]=="queued","Only unsent missions can be canceled. Stop running work using its CLI.")
                self.store.transition(item["id"],"queued","canceled")
            else:raise Invalid("Unknown mission action")
            return {"ok":True}

def handler_for(app,port):
    app.crew.port=port
    allowed_hosts={f"127.0.0.1:{port}",f"localhost:{port}"}
    allowed_origins={"http://"+h for h in allowed_hosts}
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT/"web"),**kw)
        def log_message(self,fmt,*args):pass
        def end_headers(self):
            self.send_header("X-Content-Type-Options","nosniff");self.send_header("Cache-Control","no-store")
            self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            super().end_headers()
        def response(self,value,status=200):
            payload=json.dumps(value,ensure_ascii=False).encode()
            self.send_response(status);self.send_header("Content-Type","application/json; charset=utf-8");self.send_header("Content-Length",str(len(payload)));self.end_headers();self.wfile.write(payload)
        def guard(self,mutate=False):
            require(self.headers.get("Host") in allowed_hosts,"Invalid host")
            require(self.headers.get("X-OPW-Client")=="1","Missing local client header")
            if mutate:require(self.headers.get("Origin") in allowed_origins,"Invalid origin")
        def api(self,mutate):
            try:
                u=urlsplit(self.path);query=parse_qs(u.query)
                bridge=mutate and u.path=="/api/crew"
                if bridge:
                    require(self.headers.get("Host") in allowed_hosts and not self.headers.get("Origin"),"Invalid dispatcher origin")
                else:self.guard(mutate)
                if mutate and not bridge:
                    credentials = self.headers.get_all("Authorization", [])
                    if len(credentials) != 1 or not secrets.compare_digest(
                            credentials[0].encode(), ("Bearer " + app.owner_token).encode()):
                        return self.response({"error":"Owner authentication required"},403)
                q={}
                if mutate:
                    require(self.headers.get("Content-Type","").split(";")[0]=="application/json","JSON required")
                    limit=MAX_SESSION_BODY if u.path=="/api/session" else MAX_BODY
                    n=int(self.headers.get("Content-Length","0"));require(0<n<=limit,"Invalid payload size")
                    q=json.loads(self.rfile.read(n));require(isinstance(q,dict),"Expected object")
                if bridge:
                    auth=self.headers.get("Authorization","")
                    require(auth.startswith("Bearer ") and len(auth)<200,"Captain capability required")
                    args=q.get("arguments",{})
                    require(isinstance(args,dict),"Invalid dispatcher arguments")
                    with app.lock:return self.response(app.crew.call(auth[7:],q.get("action"),args))
                if u.path=="/api/health" and not mutate:return self.response({"version":"1.3.1","hc":bool(app.core.binary),"execution":app.enabled})
                if u.path=="/api/runtimes" and not mutate:
                    inventory=getattr(app.crew.adapters,"inventory",None)
                    if inventory and parse_qs(u.query).get("catalog")==["1"]:
                        return self.response(inventory(app.enabled))
                    return self.response(app.crew.adapters.diagnostics(app.enabled))
                if u.path=="/api/runtimes" and mutate:
                    if q.get("action")=="register" and isinstance(q.get("manifest"),dict) and q["manifest"].get("driver")=="local-process":
                        app.execution()
                    with app.lock:return self.response(app.crew.adapters.change(q))
                if u.path=="/api/monitoring":
                    from .monitoring import summary,configure,add_rate,csv_export
                    if not mutate:
                        q={k:v[0] for k,v in query.items()}
                    w=app.workspace(q.get("workspace"))
                    require(w.get("persistHistory"),"Enable workspace history to inspect monitoring data")
                    if mutate:
                        if q.get("action")=="settings": return self.response(configure(app.store,w,q))
                        if q.get("action")=="rate": return self.response(add_rate(app.store,w["id"],q))
                        raise Invalid("Unknown monitoring action")
                    result=summary(app.store,w["id"],q)
                    if q.get("format")=="csv": return self.response({"csv":csv_export(result)})
                    if q.get("format")!="json":
                        result["health"]=[{k:r.get(k) for k in ("id","version","installed","worker","captain","auth","reason")}
                            for r in app.crew.adapters.diagnostics(app.enabled)]
                        try:
                            result["sessions"]=[{k:r.get(k) for k in ("address","worker","runtime","model","status","managed")}
                                for r in app.rooms()["rooms"].get(w["id"],[])][:100]
                        except (CoreError,ValueError,OSError): result["sessions"]=[]
                        for row in result["health"]:
                            if row.get("reason") and ("/" in row["reason"] or "\\" in row["reason"]):
                                row["reason"]="Check runtime configuration and local diagnostics"
                    return self.response(result)
                if u.path=="/api/state":
                    if mutate:
                        rev=q.get("revision");require(type(rev) is int,"Revision required")
                        with app.lock:new=app.store.put(validate(q.get("config"),app.crew.adapters),rev)
                        return self.response({"revision":new})
                    return self.response(app.store.get())
                if u.path=="/api/rooms" and not mutate:return self.response(app.rooms())
                if u.path=="/api/sessions" and not mutate:return self.response(app.core.list())
                if u.path=="/api/folders" and mutate:return self.response(app.folders(q))
                if u.path=="/api/project/validate" and mutate:
                    path=Path(text(q.get("path"),4096,True))
                    require(path.is_absolute(),"Project path must be absolute")
                    path=path.resolve();require(path.is_dir(),"Project directory does not exist")
                    return self.response({"path":str(path),"name":path.name or "Project"})
                if u.path=="/api/session" and mutate:return self.response(app.session(q))
                if u.path=="/api/terminal" and mutate:return self.response(app.terminal(q))
                if u.path=="/api/mission-count" and not mutate:
                    wid=query.get("workspace",[""])[0];app.workspace(wid)
                    with app.store.db() as db:
                        count=db.execute("""SELECT count(*) FROM missions m WHERE m.workspace=? AND m.status='approval'
                            AND EXISTS (SELECT 1 FROM decisions d WHERE d.mission=m.id AND d.status='pending')""",(wid,)).fetchone()[0]
                    return self.response({"pending":count})
                if u.path=="/api/missions":
                    if mutate:
                        if q.get("action") in ("approve","deny","reconcile","cancel"):
                            require(type(q.get("epoch")) is int and q.get("repo") and q.get("workspace"),
                                    "Mission workspace, repo and integer epoch required")
                        return self.response(app.mission(q))
                    id=query.get("workspace",[""])[0];app.workspace(id);return self.response(app.store.missions(id))
                if u.path=="/api/project/file" and mutate:
                    _,_,path=app.context(q,worker=False)
                    root=Path(path).resolve(); name=text(q.get("file"),4096,True)
                    require(not Path(name).is_absolute(),"Use a repository-relative path")
                    target=(root/name).resolve()
                    require(target.is_relative_to(root),"File outside repository")
                    require(not any(part.startswith('.') for part in target.relative_to(root).parts),"Hidden files are not available")
                    require(target.suffix.lower() in {".md",".txt",".go",".py",".js",".ts",".tsx",".jsx",".css",".html",".json",".yaml",".yml",".sql",".rs",".java",".php",".sh",".toml"},"Unsupported file type")
                    require(target.is_file(),"File not found; use its repository-relative path")
                    with target.open("rb") as stream: raw=stream.read(262145)
                    require(len(raw)<=262144 and b"\x00" not in raw,"File too large or binary")
                    return self.response({"path":str(target.relative_to(root)),"content":raw.decode("utf-8")})
                if u.path=="/api/git" and mutate:
                    _,_,path=app.context(q,worker=False)
                    if q.get("action")=="create":
                        app.execution()
                        with app.lock:return self.response(create_worktree(path,app.store.path.parent,q.get("branch")))
                    return self.response(inspect_git(path,q.get("worktree"),q.get("file")))
                return self.response({"error":"Not found"},404)
            except Conflict as e:return self.response({"error":str(e)},409)
            except (Invalid,CoreError,ValueError,TypeError,KeyError) as e:return self.response({"error":str(e)},400)
            except Exception as e:
                print(type(e).__name__,file=sys.stderr);return self.response({"error":"Internal error"},500)
        def do_GET(self):
            if self.path.startswith("/api/"):return self.api(False)
            if self.headers.get("Host") not in allowed_hosts:return self.send_error(403)
            super().do_GET()
        def do_POST(self):return self.api(True)
        def list_directory(self,path):return self.send_error(404)
    return Handler

def port_number(value):
    try:n=int(value)
    except (ValueError,TypeError):raise argparse.ArgumentTypeError("Port must be a number between 1024 and 65535")
    if not 1024<=n<=65535:raise argparse.ArgumentTypeError("Port must be between 1024 and 65535")
    return n

def main():
    p=argparse.ArgumentParser();p.add_argument("--port",type=port_number,default=os.environ.get("OPW_PORT","8080"),help="Local HTTP port (default: OPW_PORT or 8080)");p.add_argument("--data",default=os.environ.get("OPW_DATA",str(Path.home()/".local/share/onepiece-world")));p.add_argument("--enable-exec",action="store_true")
    args=p.parse_args();app=App(Store(Path(args.data)/"world.sqlite3"),Core(),args.enable_exec)
    try:server=ThreadingHTTPServer(("127.0.0.1",args.port),handler_for(app,args.port))
    except OSError as e:p.exit(1,f"Cannot listen on 127.0.0.1:{args.port}: {e}. Choose another --port.\n")
    print(f"Onepiece World http://127.0.0.1:{args.port} | execution {'ON' if args.enable_exec else 'OFF'}",flush=True)
    stopped=threading.Event()
    def monitor():
        while not stopped.wait(2):
            try:
                with app.lock:app.crew.tick()
            except Exception as error:print("Crew monitor:",type(error).__name__,file=sys.stderr)
    monitor_thread=threading.Thread(target=monitor,daemon=True)
    monitor_thread.start()
    try:
        with tempfile.NamedTemporaryFile(dir=app.store.path.parent, prefix=".owner-", mode="w") as credential:
            credential.write(app.owner_token)
            credential.flush()
            print("Owner credential file (valid until shutdown):", credential.name, flush=True)
            server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        stopped.set();monitor_thread.join()
        with app.lock:
            for addr in list(app.crew.managed.running):
                parent=app.crew.active(addr)
                app.crew.managed.cancel(addr,parent["id"] if parent else None)
                if parent:app.store.transition(parent["id"],parent["status"],"uncertain","Server stopped during a Captain turn.")
        app.attachments.close_all();server.server_close()
if __name__=="__main__":main()
