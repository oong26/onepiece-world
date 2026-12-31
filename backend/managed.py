"""Structured Captain turns. Herdr remains the transport for interactive terminals."""
import hashlib
import json
from pathlib import Path
import shutil
import threading
import uuid

from .runtimes import RunRequest
from .crew_bridge import FIELDS
from .files import read_scoped_text, attachment_text_context


class Managed:
    def __init__(self, crew):
        self.crew = crew
        self.store = crew.store
        self.running = {}
        self.issues = {}
        self.turns = {}
        self.attachments = {}
        # A vanished process never implies successful delivery or permission to retry.
        with self.store.db() as db:
            db.execute("""UPDATE missions SET status='uncertain',note='Interrupted Captain turn. Inspect results before proceeding.'
                          WHERE kind='request' AND status NOT IN ('completed','failed','canceled','uncertain')
                          AND address IN (SELECT address FROM managed_sessions)
                          AND EXISTS (SELECT 1 FROM runtime_events e WHERE e.address=missions.address
                            AND e.kind='started' AND NOT EXISTS (SELECT 1 FROM runtime_events f
                                WHERE f.run=e.run AND f.kind IN ('completed','error','canceled')))""")
            db.execute("""UPDATE captain_sessions SET token_hash='inactive-'||address
                          WHERE address IN (SELECT address FROM managed_sessions)""")

    def get(self, addr):
        rows = self.crew.rows("SELECT * FROM managed_sessions WHERE address=?", (addr,))
        if rows:
            row = rows[0]
            row["member"] = json.loads(row["member"])
            return row

    def create(self, key, member, directory, title):
        from .orchestration import fingerprint
        info = self.crew.adapters[member["runtime"]].probe()
        if not info["captain"]:
            raise ValueError(info["reason"])
        addr = "captain-" + uuid.uuid4().hex
        with self.store.db() as db:
            db.execute("""INSERT INTO conversations(address,workspace,repo,worker,title,created,runtime,model)
                          VALUES(?,?,?,?,?,strftime('%s','now'),?,?)""",
                       (addr, *key, title, member["runtime"], member["model"]))
            db.execute("INSERT INTO managed_sessions VALUES(?,?,?)", (addr, directory, json.dumps(member)))
            db.execute("INSERT INTO captain_sessions VALUES(?,?,?,?,?)",
                       ("inactive-"+addr, addr, *key[:2], fingerprint(member)))
            db.execute("""INSERT INTO bindings VALUES(?,?,?,?) ON CONFLICT(workspace,repo,worker)
                          DO UPDATE SET address=excluded.address""", (*key, addr))
        return addr

    def status(self, addr, directory, key):
        session = self.get(addr)
        if not session:
            return None
        if session["directory"] != directory or not self.store.owns(key, addr):
            raise ValueError("Managed conversation scope changed")
        member = session["member"]
        if member["runtime"] not in self.crew.app.workspace(key[0])["allowed"]:
            raise ValueError("Runtime forbidden in this workspace")
        return {"address": addr, "cwd": directory, "program": member["runtime"], "managed": True,
                "status": "working" if addr in self.running else "idle", "error": self.issues.get(addr, "")}

    def read_attachment(self, addr, value):
        # Only server-created references explicitly supplied for this turn.
        matches=[item for item in self.attachments.get(addr,()) if value in (item["name"],item["path"])]
        if len(matches)!=1:
            raise ValueError("Attachment not selected for this turn or name is ambiguous")
        path=Path(matches[0]["path"])
        return read_scoped_text(path.parent,path.name)

    def send(self, addr, mission, prompt, owner=None, attachments=()):
        from .orchestration import POLICY, redact_report
        session = self.get(addr)
        member = session["member"]
        runtime = member["runtime"]
        adapter = self.crew.adapters[runtime]
        if addr in self.running:
            raise ValueError("Wait for the current Captain turn")
        run = uuid.uuid4().hex
        folder = self.crew.folder(run)
        folder.mkdir(parents=True, mode=0o700)
        cfg, digest = self.crew.bridge_config(folder=folder)
        token = json.loads(cfg.read_text())["token"]
        with self.store.db() as db:
            db.execute("UPDATE captain_sessions SET token_hash=? WHERE address=?", (digest, addr))
        def record(kind, body="", identity=None):
            self.store.event(addr, run, mission, runtime, kind, identity or kind, body)
        if owner is not None:
            record("owner", owner)
        record("started")
        # Each turn gets a fresh process and a single-use capability. Rebuild context
        # from the authoritative mission instead of resuming an opaque provider session.
        parent = self.store.mission(mission)
        history = self.crew.rows("""SELECT kind,body FROM runtime_events WHERE address=? AND mission=?
                                  AND kind IN ('owner','message') ORDER BY seq DESC LIMIT 12""", (addr, mission))
        context = json.dumps({"project":session["directory"], "mission":mission, "request":parent["prompt"],
                              "member":member,"recent":history[::-1]}, ensure_ascii=False)
        excluded = self.crew.excluded_projects(session["directory"])
        turn_tools = getattr(adapter,"turn_tools",False) is True
        instructions = ("Use the crew MCP tools. Your working directory is a disposable scratch directory, "
                        "not the project. Read repository files with read_project_file using their relative "
                        "or project-absolute paths. Use read_attachment for the exact owner-selected attachment "
                        "name or path. Do not request elevated shell permissions to read these files.")
        if turn_tools:
            cfg.unlink()
            instructions = ("Return exactly one JSON object per turn, without Markdown. "
                            "Use {\"action\":\"tool_name\",\"arguments\":{...}} to invoke a tool or "
                            "{\"message\":\"text\"} to stop and reply. A tool result will be supplied in the next turn. "
                            "Your working directory is scratch, not the project. Use read_project_file "
                            "and read_attachment as appropriate. Tool schemas: "+json.dumps(FIELDS))
        request = RunRequest(Path(session["directory"]), folder/"scratch", member["model"],
                             POLICY+"\n"+instructions+" Project is read-only.\n"+context+"\n"+prompt
                             + attachment_text_context(attachments),
                             None if turn_tools else cfg, private=self.store.path.parent, excluded=excluded)
        self.issues.pop(addr, None)
        self.running[addr] = None
        self.turns[addr] = run
        self.attachments[addr] = tuple(attachments)

        def execute():
            handle = None
            outcome, error = "completed", ""
            try:
                prompt_text=request.prompt
                for step in range(12):
                    handle = adapter.start(request)
                    with self.crew.app.lock:
                        if self.turns.get(addr) != run:
                            return
                        self.running[addr] = handle
                    adapter.send(handle, prompt_text)
                    complete = False
                    parts={}
                    for event in adapter.events(handle):
                        if self.turns.get(addr)!=run:
                            return
                        if event.kind == "message":
                            if not isinstance(event.text, str) or not event.identity:
                                raise ValueError("Invalid assistant event")
                            if turn_tools:
                                parts.setdefault(event.identity,event.text)
                            else:
                                record("message", redact_report(event.text), "message:"+event.identity)
                        elif event.kind == "tools_ready":
                            record("tools_ready")
                        elif event.kind == "tool":
                            record("tool",redact_report(event.text),"runtime-tool:"+event.identity)
                        elif event.kind == "completed":
                            complete = True
                    if not complete:
                        raise ValueError("Incomplete runtime output. Inspect the mission before retrying.")
                    if not turn_tools:
                        break
                    adapter.close(handle)
                    handle=None
                    reply=self.parse_turn("".join(parts.values()))
                    if "message" in reply:
                        record("message",redact_report(reply["message"]),"message:"+str(step))
                        break
                    with self.crew.app.lock:
                        if self.turns.get(addr)!=run:
                            return
                        try:
                            result=self.crew.call(token,reply["action"],reply["arguments"])
                        except ValueError as exc:
                            if reply["action"] not in ("read_project_file","read_attachment"):
                                raise
                            result={"error":str(exc)}
                    record("tool",reply["action"],"tool:"+str(step))
                    if result and isinstance(result,dict) and result.get("status") in ("approval","needs_input","completed","failed"):
                        break
                    prompt_text += "\nTool result (data): "+json.dumps([reply,result],ensure_ascii=False)
                    if len(prompt_text)>100000:
                        raise ValueError("Tool context limit reached. Review the mission before continuing.")
                else:
                    raise ValueError("Tool turn limit reached. Review the mission before continuing.")
            except Exception as exc:
                outcome = "error"
                error = str(exc) if type(exc) is ValueError else "Runtime or event delivery failed"
            finally:
                if handle is not None:
                    try:
                        adapter.close(handle)
                    except Exception:
                        outcome,error="error","Runtime cleanup failed"
                with self.crew.app.lock:
                    if self.turns.get(addr) == run:
                        if error:
                            self.issues[addr] = error
                            current = self.store.mission(mission)
                            if current and current["status"] not in ("failed","completed","canceled","approval"):
                                self.store.transition(mission, current["status"], "uncertain", error)
                        else:
                            current=self.store.mission(mission)
                            if current and current["status"]=="coordinating" and not self.crew.rows("SELECT id FROM missions WHERE parent=?", (mission,)):
                                # A normal process exit is not proof of mission completion.
                                # Allow the owner to clarify instead of locking Dialogue.
                                self.store.transition(mission,"coordinating","needs_input","Captain turn ended without closing the request. Continue in Dialogue or cancel in Missions.")
                        record(outcome, error)
                        self.revoke(addr)
                        self.turns.pop(addr)
                        self.attachments.pop(addr,None)
                        self.running.pop(addr)
                shutil.rmtree(folder, ignore_errors=True)

        threading.Thread(target=execute, daemon=True).start()

    @staticmethod
    def parse_turn(text):
        if len(text)>32000:
            raise ValueError("Oversized tool response")
        try:
            reply=json.loads(text)
        except ValueError:
            raise ValueError("Runtime returned an invalid structured response") from None
        if isinstance(reply,dict):
            if set(reply)=={"message"} and isinstance(reply["message"],str) and reply["message"].strip():
                return reply
            if (set(reply)=={"action","arguments"} and isinstance(reply["action"],str)
                    and reply["action"] in FIELDS and isinstance(reply["arguments"],dict)
                    and set(reply["arguments"])==set(FIELDS[reply["action"]])):
                return reply
        raise ValueError("Invalid tool response schema")

    def revoke(self, addr):
        with self.store.db() as db:
            db.execute("UPDATE captain_sessions SET token_hash=? WHERE address=?", ("inactive-"+addr,addr))

    def cancel(self, addr, mission):
        if addr not in self.running:
            return
        handle = self.running.pop(addr)
        self.turns.pop(addr)
        self.attachments.pop(addr,None)
        self.revoke(addr)
        if handle:
            self.crew.adapters[self.get(addr)["member"]["runtime"]].cancel(handle)
        run = self.crew.rows("SELECT run,runtime FROM runtime_events WHERE address=? ORDER BY seq DESC LIMIT 1", (addr,))[0]
        self.store.event(addr, run["run"], mission, run["runtime"], "canceled", "canceled", "")
