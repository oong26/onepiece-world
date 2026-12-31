"""Entry point for one registered worker attempt inside a Herdr terminal."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

if __package__:
    from .prompts import BASE
else:
    from prompts import BASE


def record(folder, name, value):
    tmp = folder / (name + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False))
    tmp.replace(folder / name)


def diagnostic(message):
    """Classify runtime errors without retaining prompts, tokens or provider logs."""
    value = message.lower()
    for markers, description in (
        (("unauthorized", "authentication", "login required", "401"), "Authentication failed"),
        (("model not found", "unknown model", "invalid model"), "Configured model unavailable"),
        (("rate limit", "429", "insufficient quota"), "Provider rate limit or quota exceeded"),
        (("trusted directory", "git repository"), "Runtime requires a trusted Git checkout"),
        (("connection refused", "connect timeout", "timed out", "unable to connect"), "Provider connection failed"),
        (("permission denied", "approval required"), "Runtime requires owner permission"),
    ):
        if any(marker in value for marker in markers):
            return description
    return ""


def execute(folder):
    cfg = json.loads((folder / "input.json").read_text())
    member = cfg["member"]
    runtime = member["runtime"]
    model = ["--model", member["model"]] if member["model"] else []
    prompt = json.dumps(cfg, ensure_ascii=False)
    if runtime == "codex":
        argv = ["codex", "exec", "--no-subagents", "--output-last-message", str(folder / "answer"),
                *model, "--", BASE + "\n" + prompt]
    elif runtime == "opencode":
        argv = ["opencode", "run", "--format", "json", *model, "--", BASE + "\n" + prompt]
    else:
        raise ValueError("Unsupported worker runtime")
    # Never forward raw provider stderr, tool traces or credentials to the task record.
    with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, errors="replace") as process:
        errors = set()
        def consume_stderr():
            for line in process.stderr:
                reason = diagnostic(line)
                if reason:
                    errors.add(reason)
        reader = threading.Thread(target=consume_stderr, daemon=True)
        reader.start()
        record(folder, "started", {"pid": process.pid})
        print("Registered worker started.", flush=True)
        parts = []
        failed = False
        for line in process.stdout:
            if runtime == "codex":
                continue
            try:
                event = json.loads(line)
                if event.get("type") == "text":
                    parts.append(event["part"]["text"][:16000])
                elif event.get("type") == "error":
                    failed = True
                    errors.add(diagnostic(line))
            except (ValueError, KeyError, AttributeError, TypeError):
                continue
        code = process.wait()
        reader.join()
    if code or failed:
        details = ", ".join(sorted(errors - {""})) or "Check provider authentication, model, and permissions"
        raise ValueError(f"{runtime} failed (exit {code}). {details}.")
    if runtime == "codex":
        parts = [(folder / "answer").read_text()[:16000]]
    report = "\n".join(parts).strip()[:16000]
    if not report:
        raise ValueError("Worker exited without a final report")
    return report


if __name__ == "__main__":
    os.umask(0o077)
    directory = Path(sys.argv[1])
    try:
        report = execute(directory)
        outcome = {"status": "review", "note": report}
    except (OSError, ValueError) as error:
        outcome = {"status": "failed", "note": str(error)[:500]}
    record(directory, "result", outcome)
    print(outcome["status"], flush=True)
    sys.exit(int(outcome["status"] == "failed"))
