#!/usr/bin/env python3
"""Offline SDK example, not a production AI provider."""
import json
import hashlib
import sys

if sys.argv[1:] != ["--opw-adapter-v1"]:
    sys.exit(2)
request=json.loads(sys.stdin.readline(262145))
if request.get("protocol") != "1.0":
    sys.exit(2)
if request["mode"]=="probe":
    text="OPW SDK worker probe" if request["role"]=="worker" else '{"action":"list_crew","arguments":{}}'
    identity="probe"
elif request["mode"]=="run":
    identity="fixture"
    prompt=request["prompt"]
    if request["role"]=="worker":
        text="Reference local adapter only. No files changed. No tests run."
    elif prompt.startswith("Read-only handover rehearsal."):
        text=hashlib.sha256(prompt.partition("\n")[2].encode()).hexdigest()
    elif "\nTool result (data): " in prompt:
        text=json.dumps({"message":"Reference local adapter checked crew availability. No work performed."})
    else:
        text=json.dumps({"action":"list_crew","arguments":{}})
else:
    sys.exit(2)
print(json.dumps({"kind":"message","id":identity,"text":text}),flush=True)
print('{"kind":"completed"}',flush=True)
