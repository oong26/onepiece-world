"""Owner-reviewed local process SDK. No dynamic imports, shell snippets or downloads."""
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import stat
import subprocess
import tempfile
import threading
import time
from functools import lru_cache

if __package__:
    from .runtimes import CLI, Event, RunRequest, SANDBOX, sandbox_profile, isolation_available
    from .crew_bridge import FIELDS
    from .monitoring import normalize
else:
    from runtimes import CLI, Event, RunRequest, SANDBOX, sandbox_profile, isolation_available
    from crew_bridge import FIELDS
    from monitoring import normalize

MAX_EVENT = 64 * 1024
MAX_OUTPUT = 512 * 1024
MAX_INPUT = 256 * 1024
TRUST_DIR = Path.home() / ".local/bin/opw-adapters"


def check_manifest(manifest):
    roles = manifest.get("roles")
    if roles not in (["worker"], ["worker", "captain"]):
        raise ValueError("Invalid local adapter roles")
    expected = {"id","manifestVersion","adapterApiVersion","adapterVersion","driver","permissions","roles","executable","sha256"}
    path = manifest.get("executable")
    digest = manifest.get("sha256")
    if (set(manifest) != expected or type(manifest.get("manifestVersion")) is not int
            or manifest["manifestVersion"] != 1 or manifest["adapterApiVersion"] != "1.0"
            or manifest["adapterVersion"] != "1.0.0" or manifest["driver"] != "local-process"
            or manifest["permissions"] != (["crew"] if "captain" in roles else [])
            or not isinstance(path,str) or len(path)>4096 or not Path(path).is_absolute()
            or ".." in Path(path).parts or not isinstance(digest,str) or not re.fullmatch("[a-f0-9]{64}",digest)):
        raise ValueError("Invalid local process manifest, version, permissions or digest")
    if Path(path).parent != TRUST_DIR or Path(path).name.startswith("."):
        raise ValueError("Use an absolute executable directly in ~/.local/bin/opw-adapters")
    return LocalProcess(manifest)


class LocalProcess(CLI):
    turn_tools = True

    def __init__(self, manifest):
        self.id = manifest["id"]
        self.path = Path(manifest["executable"])
        self.digest = manifest["sha256"]
        self.captain = "captain" in manifest["roles"]
        self.permissions = frozenset(FIELDS) if self.captain else frozenset()

    def identity(self):
        try:
            # Canonical directory must itself be trusted; refuse symlinked entry
            # or writable shared directories, and pin the reviewed executable.
            root = TRUST_DIR.resolve(strict=True)
            d = TRUST_DIR.lstat()
            if root != TRUST_DIR or not stat.S_ISDIR(d.st_mode) or d.st_uid != os.getuid() or d.st_mode & 0o022:
                raise ValueError("Untrusted adapter directory")
            for parent in root.parents:
                st=parent.stat()
                if st.st_uid not in (0,os.getuid()) or st.st_mode & 0o022:
                    raise ValueError("Untrusted adapter path ancestor")
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd,"rb") as f:
                st = os.fstat(f.fileno())
                if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid()
                        or st.st_mode & 0o6022 or not st.st_mode & stat.S_IXUSR or st.st_size>16_000_000):
                    raise ValueError("Adapter must be an owner-controlled executable regular file")
                if hashlib.file_digest(f,"sha256").hexdigest() != self.digest:
                    raise ValueError("Adapter digest changed; review and re-register")
                after=os.fstat(f.fileno())
                if (st.st_size,st.st_mtime_ns,st.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):
                    raise ValueError("Adapter changed during validation")
            return (str(self.path),st.st_dev,st.st_ino,st.st_ctime_ns,self.digest)
        except OSError:
            raise ValueError("Adapter executable unavailable or unsafe") from None

    def _spawn(self, request, probing=False):
        identity = self.identity()
        if not isolation_available():
            raise ValueError("Local adapter requires verified macOS sandbox isolation")
        if any(self.path.is_relative_to(p.resolve()) for p in (request.project,*request.excluded,
                *((request.private,) if request.private else ()))):
            raise ValueError("Adapter must be outside project and private data directories")
        request.scratch.mkdir(mode=0o700,parents=True,exist_ok=True)
        # Never expose bridge capabilities or server credentials. Captain actions
        # go through the host JSON turn parser, worker reports through events.
        isolated = RunRequest(request.project,request.scratch,request.model,"",worker=request.worker,
                              private=request.private,excluded=request.excluded)
        profile = sandbox_profile(isolated)
        protected=(request.project,*request.excluded,*((request.private,) if request.private else ()))
        safe_path = []
        for part in os.environ.get("PATH",os.defpath).split(os.pathsep):
            candidate=Path(part)
            if candidate.is_absolute() and not any(candidate.resolve().is_relative_to(p.resolve()) for p in protected):
                safe_path.append(part)
        env = {"PATH":os.pathsep.join(safe_path) or os.defpath,"HOME":str(request.scratch),
               "TMPDIR":str(request.scratch)}
        # Credential values are never persisted. Dedicated, adapter-specific
        # environment variables are passed only to actual approved runs.
        prefix = "OPW_ADAPTER_" + self.id.upper().replace("-","_") + "_"
        if probing:
            profile += "(deny network*)"
        else:
            env.update({k:v for k,v in os.environ.items() if k.startswith(prefix)})
        if self.identity()!=identity:
            raise ValueError("Adapter changed before start")
        handle = subprocess.Popen([SANDBOX,"-p",profile,str(self.path),"--opw-adapter-v1"],
                                  cwd=request.project if request.worker else request.scratch,
                                  env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL,start_new_session=not request.worker,bufsize=0)
        handle.opw_request=request
        handle.opw_probe=probing
        handle.opw_deadline=time.monotonic()+(5 if probing else 900)
        return handle

    def send(self, handle, message):
        request=handle.opw_request
        if not isinstance(message,str):
            raise ValueError("Invalid adapter input")
        payload=json.dumps(dict(protocol="1.0",mode="probe" if handle.opw_probe else "run",
                                role="worker" if request.worker else "captain",
                                model=request.model,prompt=message,
                                project=str(request.project),scratch=str(request.scratch)),ensure_ascii=False).encode()+b"\n"
        if len(payload)>MAX_INPUT:
            raise ValueError("Adapter input exceeds protocol budget")
        # Avoid blocking the World mission lock on a process that never reads stdin.
        def write():
            try:
                with handle.stdin:
                    view=memoryview(payload)
                    while view:
                        sent=handle.stdin.write(view)
                        if not sent: break
                        view=view[sent:]
            except (OSError,ValueError):
                pass
        handle.opw_writer=threading.Thread(target=write,daemon=True)
        handle.opw_writer.start()

    def events(self, handle):
        buffer=b""
        count=0
        ids=set()
        complete=False
        total=0
        with selectors.DefaultSelector() as selector:
            selector.register(handle.stdout,selectors.EVENT_READ)
            while True:
                remaining=handle.opw_deadline-time.monotonic()
                if remaining<=0 or not selector.select(remaining):
                    raise ValueError("Adapter response timed out")
                chunk=os.read(handle.stdout.fileno(),8192)
                if not chunk:
                    break
                total+=len(chunk)
                if total>MAX_OUTPUT:
                    raise ValueError("Adapter output exceeds protocol budget")
                buffer+=chunk
                while b"\n" in buffer:
                    raw,buffer=buffer.split(b"\n",1)
                    if len(raw)>MAX_EVENT or complete:
                        raise ValueError("Invalid adapter event sequence")
                    try: item=json.loads(raw)
                    except (UnicodeError,ValueError): raise ValueError("Malformed adapter event") from None
                    if not isinstance(item,dict):
                        raise ValueError("Malformed adapter event")
                    if item=={"kind":"completed"}:
                        complete=True
                        yield Event("completed")
                    elif (set(item)=={"kind","id","text"} and item["kind"]=="message"
                            and isinstance(item["id"],str) and 0<len(item["id"])<=128
                            and isinstance(item["text"],str) and "\0" not in item["text"]):
                        if item["id"] in ids or count>=64:
                            raise ValueError("Duplicate or excessive adapter events")
                        ids.add(item["id"]);count+=1
                        yield Event("message",item["text"],item["id"])
                    elif set(item)=={"kind","id","usage"} and item["kind"]=="usage":
                        if not isinstance(item["id"],str) or not 0<len(item["id"])<=128 or item["id"] in ids or len(ids)>=128:
                            raise ValueError("Invalid adapter usage identity")
                        ids.add(item["id"])
                        try: sample=normalize(item["usage"])
                        except ValueError: continue
                        yield Event("usage",identity=item["id"],usage=sample)
                    else:
                        raise ValueError("Unsupported adapter event")
                if len(buffer)>MAX_EVENT:
                    raise ValueError("Oversized adapter event")
        try: code=handle.wait(timeout=max(0.01,handle.opw_deadline-time.monotonic()))
        except subprocess.TimeoutExpired: raise ValueError("Adapter exit timed out") from None
        if code or buffer or not complete or not count:
            raise ValueError("Incomplete or failed adapter response")

    def close(self, handle):
        self.cancel(handle)
        handle.wait(timeout=5)
        writer=getattr(handle,"opw_writer",None)
        if writer: writer.join(timeout=1)
        handle.stdout.close()
        handle.stdin.close()

    def probe(self):
        info=dict(id=self.id, installed=False, worker=False, captain=False, structured=False, tools=False,
                  cancellation=False, isolation=False, version="1.0.0", transport="turn-json",
                  reason="Local adapter unavailable")
        try:
            identity=self.identity()
            info["installed"]=True
            if not isolation_available():
                raise ValueError("Local adapter requires verified macOS sandbox isolation")
            _verify(self.id,identity,self.captain)
        except (ValueError,OSError,subprocess.SubprocessError) as e:
            info["reason"]=str(e) if type(e) is ValueError else "Local adapter verification failed"
            return info
        return dict(info,worker=True,captain=self.captain,structured=True,tools=self.captain,cancellation=True,
                    isolation=True,reason="Offline protocol and isolation verified; provider authentication unverified")

    def start(self, request):
        info=self.probe()
        if not info["worker" if request.worker else "captain"]:
            raise ValueError(info["reason"])
        return self._spawn(request)


@lru_cache(maxsize=32)
def _verify(name,identity,captain):
    adapter=LocalProcess({"id":name,"executable":identity[0],"sha256":identity[-1],
                         "roles":["worker","captain"] if captain else ["worker"]})
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        project=root/"project"
        project.mkdir()
        for worker in ([True,False] if captain else [True]):
            request=RunRequest(project,root/("worker" if worker else "captain"),"","",worker=worker)
            handle=adapter._spawn(request,probing=True)
            try:
                adapter.send(handle,"OPW SDK probe")
                events=list(adapter.events(handle))
                expected="OPW SDK worker probe" if worker else json.dumps({"action":"list_crew","arguments":{}},separators=(",",":"))
                if events!=[Event("message",expected,"probe"),Event("completed")]:
                    raise ValueError("Adapter failed offline role protocol challenge")
            finally:
                adapter.close(handle)
        request=RunRequest(project,root/"cancel","","")
        handle=adapter._spawn(request,probing=True)
        adapter.close(handle)
        if handle.poll() is None:
            raise ValueError("Adapter cancellation not confirmed")
