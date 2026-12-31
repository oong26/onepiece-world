"""Herdr Core adapter. Only documented local commands; no shell."""
import json, os, re, shutil, subprocess
from pathlib import Path
ADDRESS = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
KEYS = frozenset(("up","down","left","right","enter","esc","tab","ctrl+c"))
RUNTIMES = {"claude": ["claude"], "codex": ["codex", "--no-daemon"], "opencode": ["opencode"]}

class CoreError(RuntimeError): pass
def address(value):
    if not isinstance(value, str) or not ADDRESS.fullmatch(value):
        raise CoreError("Invalid or non-local terminal address")
    return value

def run(argv, cwd=None, timeout=25):
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True,
                           errors="replace", timeout=timeout, shell=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise CoreError(str(e)) from e
    if p.returncode:
        raise CoreError((p.stderr or p.stdout or "Command failed")[-2000:])
    return p.stdout

def parse_json(text):
    try: return json.loads(text)
    except (ValueError, TypeError): raise CoreError("Unexpected hc JSON; inspect hc ls --json and hc --help")

def extract_sessions(raw):
    if isinstance(raw, list): rows = raw
    elif isinstance(raw, dict):
        rows = next((raw[k] for k in ("terminals","sessions","items","data") if isinstance(raw.get(k),list)), None)
    else: rows = None
    if rows is None: raise CoreError("Unsupported hc ls JSON shape; no sessions assumed")
    out=[]
    for row in rows:
        if not isinstance(row,dict): continue
        a=row.get("address") or row.get("id") or row.get("terminal")
        if not isinstance(a,str) or not ADDRESS.fullmatch(a): continue
        program=row.get("program") or row.get("app") or row.get("command") or ""
        if isinstance(program,dict): program=program.get("name") or program.get("id") or ""
        if isinstance(program,list): program=" ".join(map(str,program))
        status=row.get("status")
        if isinstance(status,dict): status=status.get("state")
        agent=row.get("agent")
        if isinstance(agent,str): program=agent
        if isinstance(agent,dict):
            status=agent.get("status") or status
            program=agent.get("app") or program
        if isinstance(status,dict): status=status.get("state")
        if isinstance(status,str):status=status.lower()
        if status not in ("working","blocked","idle","done"): status="unknown"
        labels=row.get("labels") or {}
        if isinstance(labels,list):
            labels=dict(v.split("=",1) for v in labels if isinstance(v,str) and "=" in v)
        cwd=row.get("cwd") or row.get("directory") or ""
        out.append({"address":a,"program":str(program),"status":status,"cwd":cwd if isinstance(cwd,str) else "",
                    "labels":labels if isinstance(labels,dict) else {}})
    return out

class Core:
    def __init__(self, binary=None, runner=run):
        self.binary=binary or shutil.which("hc"); self.runner=runner
    def call(self,*args):
        if not self.binary: raise CoreError("hc is not installed or not in PATH. Run scripts/doctor.sh")
        return self.runner([self.binary,*args])
    def list(self): return extract_sessions(parse_json(self.call("ls","--json")))
    def finished_attempt(self, addr, directory, key, task):
        data=parse_json(self.call("get","--json",address(addr)))
        if not isinstance(data,dict) or data.get("address")!=addr or data.get("state")!="finished":
            return None
        if not data.get("cwd") or Path(data["cwd"]).resolve()!=Path(directory):
            return None
        labels=data.get("labels") or {}
        for label,value in zip(("opw.workspace","opw.repo","opw.worker","opw.task"),(*key,task)):
            if str(labels.get(label))!=str(value):return None
        code=data.get("exit_code")
        return code if type(code) is int else None
    def read(self,a): return self.call("read",address(a),"--lines","100")[-40000:]
    def send(self,a,text):
        if not isinstance(text,str) or not text.strip() or len(text)>16000 or "\x00" in text:
            raise CoreError("Prompt must be 1–16000 characters and contain no NUL")
        return self.call("send",address(a),text)
    def keys(self,a,key):
        if not isinstance(key,str) or key not in KEYS:
            raise CoreError("Unsupported terminal key")
        return self.call("keys",address(a),key)
    def launch(self, workspace, repo, worker_index, worker, path):
        argv=list(RUNTIMES[worker["runtime"]])
        if worker.get("model"): argv.extend(["--model",worker["model"]])
        return self.launch_command(workspace, repo, worker_index, path, argv, keep=True)
    def launch_command(self, workspace, repo, worker_index, path, argv, keep=False, labels=()):
        raw=parse_json(self.call("run","--bg","--json",*(["--keep"] if keep else []),"--cwd",path,
            "--label","opw.workspace="+workspace,"--label","opw.repo="+repo,
            "--label","opw.worker="+str(worker_index),*labels,"--",*argv))
        if isinstance(raw,dict):
            for key in ("address","id","terminal"):
                val=raw.get(key)
                if isinstance(val,dict): val=val.get("address") or val.get("id")
                if isinstance(val,str) and ADDRESS.fullmatch(val): return val
        raise CoreError("Launch response not recognized. A session may have started; inspect existing sessions before retrying.")
    def detect(self):
        return [{"id":x,"installed":bool(shutil.which(x))} for x in RUNTIMES]

def git_info(path):
    if not shutil.which("git"): raise CoreError("git not installed")
    return {"branch":run(["git","--no-optional-locks","branch","--show-current"],cwd=path).strip(),
            "status":run(["git","--no-optional-locks","status","--short","--branch"],cwd=path)[-20000:],
            "worktrees":run(["git","--no-optional-locks","worktree","list","--porcelain"],cwd=path)[-20000:]}
