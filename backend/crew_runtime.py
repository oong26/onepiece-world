"""Entry point for a single registered worker attempt inside Herdr."""
import json
import os
from pathlib import Path
import sys

if __package__:
    from .adapter_sdk import verify
    from .prompts import BASE
    from .runtimes import RUNTIMES, RunRequest
else:
    from adapter_sdk import verify
    from prompts import BASE
    from runtimes import RUNTIMES, RunRequest


def record(folder, name, value):
    tmp = folder / (name + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False))
    tmp.replace(folder / name)


def execute(folder):
    cfg = json.loads((folder / "input.json").read_text())
    collect_usage=cfg.pop("collectUsage",False) is True
    member = cfg["member"]
    excluded=tuple(Path(path) for path in cfg.pop("excluded",[]))
    manifest = cfg.pop("adapterManifest", None)
    adapter = verify(manifest) if manifest is not None else RUNTIMES[member["runtime"]]
    if adapter.id != member["runtime"] or adapter.probe().get("worker") is not True:
        raise ValueError("Worker integration unavailable")
    prompt = BASE + "\nReport the result, changes, tests and blockers.\n" + json.dumps(cfg, ensure_ascii=False)
    request = RunRequest(Path.cwd(), folder / "scratch", member["model"], prompt,
                         folder / "bridge.json", worker=True, private=folder.parent.parent, excluded=excluded)
    handle = adapter.start(request)
    try:
        record(folder, "started", {"pid": handle.pid})
        print("Registered worker started.", flush=True)
        adapter.send(handle, prompt)
        parts = {}
        complete = False
        samples = {}
        for event in adapter.events(handle):
            if event.kind == "message":
                parts.setdefault(event.identity, event.text)
            elif event.kind == "usage" and collect_usage and len(samples)<128:
                samples.setdefault(event.identity,event.usage)
                try: record(folder,"usage",samples)
                except (OSError,ValueError,TypeError): pass
            elif event.kind == "completed":
                complete = True
        if not complete:
            raise ValueError("Incomplete runtime output")
        record(folder,"messages",parts)
        if (folder / "pending").exists():
            return json.loads((folder / "pending").read_text())
        report = "\n".join(parts.values()).strip()
        if not report:
            raise ValueError("Worker exited without a final report")
        return {"status": "review", "note": report[:16000]}
    finally:
        adapter.close(handle)


if __name__ == "__main__":
    os.umask(0o077)
    directory = Path(sys.argv[1])
    try:
        outcome = execute(directory)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        details = str(error) if type(error) is ValueError else "Runtime launch or event failed"
        outcome = {"status": "failed", "note": details[:500]}
    record(directory, "result", outcome)
    print(outcome["status"], flush=True)
    sys.exit(int(outcome["status"] == "failed"))
