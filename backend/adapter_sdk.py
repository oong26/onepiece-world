"""API 1.0. Only reviewed drivers ship with the host. Manifests are data."""
from collections.abc import Mapping
import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

if __package__:
    from .runtimes import ADAPTER_API_VERSION, Event, RUNTIMES, Registry
    from .local_adapter import check_manifest
else:
    from runtimes import ADAPTER_API_VERSION, Event, RUNTIMES, Registry
    from local_adapter import check_manifest


class Reference:
    """Deterministic fixture. No subprocess, filesystem or network access."""
    api_version = ADAPTER_API_VERSION
    turn_tools = True
    permissions = frozenset({"list_crew"})

    def __init__(self, name, captain):
        self.id = name
        self.captain = captain

    def start(self, request):
        if not request.worker and not self.captain:
            raise ValueError("Worker only")
        return SimpleNamespace(pid=os.getpid(), worker=request.worker, sent=False, closed=False)

    def send(self, handle, message):
        if handle.closed or handle.sent or not isinstance(message, str):
            raise ValueError("Invalid reference request")
        handle.sent = True
        handle.reply = "Reference fixture only. No work performed."
        if not handle.worker:
            if message.startswith("Read-only handover rehearsal."):
                import hashlib
                handle.reply = hashlib.sha256(message.partition("\n")[2].encode()).hexdigest()
            elif "\nTool result (data): " in message:
                handle.reply = json.dumps({"message":"Fixture checked crew availability."})
            else:
                handle.reply = json.dumps({"action":"list_crew","arguments":{}})

    def events(self, handle):
        if handle.sent and not handle.closed:
            yield Event("message", handle.reply, "fixture")
            if not handle.closed:
                yield Event("completed")

    def cancel(self, handle):
        handle.closed = True

    close = cancel

    def probe(self):
        return dict(id=self.id, installed=True, worker=True, captain=self.captain, structured=True,
                    tools=self.captain, isolation=True, cancellation=True, version="1.0.0",
                    reason="Deterministic fixture only. No provider or command execution.")


def verify(manifest):
    if not isinstance(manifest, dict):
        raise ValueError("Expected manifest object")
    name = manifest.get("id")
    if (not isinstance(name,str) or not re.fullmatch("[a-z][a-z0-9-]{1,39}", name)
            or name in RUNTIMES):
        raise ValueError("Reserved or invalid adapter ID")
    if manifest.get("driver") == "local-process":
        return check_manifest(manifest)
    captain = manifest.get("roles") == ["worker","captain"]
    expected = dict(id=name, manifestVersion=1, adapterApiVersion=ADAPTER_API_VERSION,
                    adapterVersion="1.0.0", driver="reference",
                    permissions=["list_crew"] if captain else [],
                    roles=["worker","captain"] if captain else ["worker"])
    if type(manifest.get("manifestVersion")) is not int or manifest != expected:
        raise ValueError("Unsupported driver, API, permissions or manifest fields")
    # Never call code selected by path, import name, command or environment.
    adapter = Reference(name, captain)
    request = SimpleNamespace(worker=True)
    handle = adapter.start(request)
    try:
        adapter.send(handle, "probe")
        if list(adapter.events(handle)) != [Event("message", "Reference fixture only. No work performed.", "fixture"),
                                            Event("completed")]:
            raise ValueError("Invalid adapter event protocol")
        adapter.cancel(handle)
        if list(adapter.events(handle)):
            raise ValueError("Cancellation failed")
    finally:
        adapter.close(handle)
    request.worker = False
    if captain:
        handle = adapter.start(request)
        try:
            adapter.send(handle,"probe")
            message, done = adapter.events(handle)
            if (message.kind != "message" or done != Event("completed") or
                    json.loads(message.text) != {"action":"list_crew","arguments":{}}):
                raise ValueError("Invalid tool protocol")
        finally:
            adapter.close(handle)
        return adapter
    try:
        adapter.start(request)
    except ValueError:
        return adapter
    raise ValueError("Unexpected Captain permission")


class Catalog(Mapping):
    def __init__(self, store):
        self.store = store

    def __iter__(self):
        yield from RUNTIMES
        with self.store.db() as db:
            rows = db.execute("SELECT id FROM adapters WHERE enabled ORDER BY id").fetchall()
        yield from (r[0] for r in rows)

    def __len__(self):
        return sum(1 for _ in self)

    def __getitem__(self, name):
        if name in RUNTIMES:
            return RUNTIMES[name]
        with self.store.db() as db:
            row = db.execute("SELECT manifest FROM adapters WHERE id=? AND enabled", (name,)).fetchone()
        if not row:
            raise KeyError(name)
        adapter = verify(json.loads(row[0]))
        if adapter.id != name:
            raise ValueError("Adapter identity mismatch")
        return adapter

    def diagnostics(self, enabled):
        return [info for info in self.inventory(enabled) if info["enabled"]]

    def inventory(self, enabled):
        items = [dict(info, custom=False, enabled=True) for info in RUNTIMES.diagnostics(enabled)]
        with self.store.db() as db:
            rows = db.execute("SELECT id,manifest,enabled FROM adapters ORDER BY id").fetchall()
        for name, raw, active in rows:
            manifest = json.loads(raw)
            info = dict(id=name, custom=True, enabled=bool(active), driver=manifest.get("driver"),
                        version=manifest.get("adapterVersion"), installed=False, captain=False, worker=False)
            if active and (enabled or manifest.get("driver")!="local-process"):
                try:
                    info.update(self[name].probe())
                except (ValueError, OSError) as error:
                    info["reason"] = str(error)
            else:
                info["reason"] = "Disabled by Owner"
            if not enabled:
                info.update(captain=False, worker=False)
                if active: info["reason"] = "Execution disabled. Start with --enable-exec."
            info.update(custom=True, enabled=bool(active), driver=manifest.get("driver"))
            if manifest.get("executable"): info["executable"] = manifest["executable"]
            items.append(info)
        return items

    def change(self, q):
        if set(q) - {"action","trusted","id","manifest"}:
            raise ValueError("Unknown registration fields")
        if q.get("trusted") is not True:
            raise ValueError("Explicit owner trust required")
        action = q.get("action")
        with self.store.atomic() as db:
            if action == "register":
                manifest = q.get("manifest")
                adapter = verify(manifest)
                name = adapter.id
                if manifest.get("driver") == "local-process":
                    path = adapter.path.resolve()
                    private = self.store.path.parent.resolve()
                    # This executes only an explicitly trusted, pinned adapter.
                    spaces = (self.store.get()["config"] or {}).get("spaces",[])
                    if path.is_relative_to(private) or any(path.is_relative_to(Path(r["path"]).resolve()) for w in spaces for r in w["repositories"]):
                        raise ValueError("Adapter must be outside registered checkout and private data")
                    info = adapter.probe()
                    if not info["worker"] or ("captain" in manifest["roles"] and not info["captain"]):
                        raise ValueError(info["reason"])
                if db.execute("SELECT 1 FROM adapters WHERE id=?", (name,)).fetchone():
                    raise ValueError("Duplicate adapter")
                db.execute("INSERT INTO adapters VALUES(?,?,1)", (name,json.dumps(manifest)))
            else:
                name = q.get("id")
                if action not in ("enable","disable","remove") or not isinstance(name,str):
                    raise ValueError("Invalid adapter operation")
                row = db.execute("SELECT manifest FROM adapters WHERE id=?", (name,)).fetchone()
                if not row or verify(json.loads(row[0])).id != name:
                    raise ValueError("Unknown adapter")
                spaces = (self.store.get()["config"] or {}).get("spaces",[])
                if action != "enable" and any(name in w["allowed"] for w in spaces):
                    raise ValueError("Remove workspace references first")
                if action != "enable" and db.execute("""SELECT 1 FROM conversations c JOIN missions m
                        ON c.address=m.address WHERE c.runtime=? AND m.status NOT IN
                        ('completed','failed','canceled')""",(name,)).fetchone():
                    raise ValueError("Finish active adapter missions first")
                if action == "remove":
                    db.execute("DELETE FROM adapters WHERE id=?", (name,))
                else:
                    db.execute("UPDATE adapters SET enabled=? WHERE id=?", (action=="enable",name))
            return dict(id=name,action=action)

