import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from backend import local_adapter
from backend.adapter_sdk import Catalog, verify
from backend.runtimes import RunRequest, Event
from backend.store import Store

EXAMPLE=Path(__file__).resolve().parents[1]/"examples/local-adapter.py"


class ExternalAdapterTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory(dir=Path.home())
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name).resolve()
        self.trusted=self.root/"trusted"
        self.trusted.mkdir(mode=0o700)
        self.binary=self.trusted/"driver"
        shutil.copyfile(EXAMPLE,self.binary)
        self.binary.chmod(0o700)
        self.manifest=dict(id="fixture-external",manifestVersion=1,adapterApiVersion="1.0",
                          adapterVersion="1.0.0",driver="local-process",roles=["worker","captain"],
                          permissions=["crew"],executable=str(self.binary),
                          sha256=hashlib.sha256(self.binary.read_bytes()).hexdigest())
        self.enterContext(patch.object(local_adapter,"TRUST_DIR",self.trusted))
        self.addCleanup(local_adapter._verify.cache_clear)

    def test_validation_and_unavailable_sandbox(self):
        adapter=verify(self.manifest)
        self.assertEqual(adapter.identity()[-1],self.manifest["sha256"])
        for bad in (dict(executable="/bin/sh"),dict(sha256="x"),dict(permissions=["shell"]),
                    dict(arguments=["--unsafe"]),dict(adapterApiVersion="2.0")):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                verify({**self.manifest,**bad})
        with patch.object(local_adapter,"isolation_available",return_value=False):
            self.assertFalse(adapter.probe()["captain"])
            with self.assertRaisesRegex(ValueError,"sandbox"):
                Catalog(Store(self.root/"data"/"db")).change(dict(action="register",trusted=True,manifest=self.manifest))
        self.binary.write_text("modified")
        with self.assertRaisesRegex(ValueError,"digest changed"): adapter.identity()
        self.binary.unlink()
        self.binary.symlink_to(EXAMPLE)
        with self.assertRaises(ValueError): adapter.identity()

    def test_protocol_and_registration_with_disposable_process(self):
        # Only this test replaces sandbox-exec with a forwarding fixture. It
        # tests transport/contract behavior, not production OS isolation.
        wrapper=self.root/"sandbox-fixture"
        wrapper.write_text('#!/bin/sh\nshift 2\nexec "$@"\n')
        wrapper.chmod(0o700)
        with patch.object(local_adapter,"SANDBOX",str(wrapper)),patch.object(local_adapter,"isolation_available",return_value=True):
            catalog=Catalog(Store(self.root/"data"/"db"))
            q=dict(action="register",trusted=True,manifest=self.manifest)
            self.assertEqual(catalog.change(q)["id"],self.manifest["id"])
            adapter=catalog[self.manifest["id"]]
            self.assertTrue(adapter.probe()["captain"])
            self.assertTrue(adapter.probe()["worker"])
            project=self.root/"project";project.mkdir()
            for worker in (False,True):
                req=RunRequest(project,self.root/("w" if worker else "c"),"example-model","",worker=worker)
                handle=adapter.start(req)
                try:
                    adapter.send(handle,"Owner prompt")
                    events=list(adapter.events(handle))
                    self.assertEqual(events[-1],Event("completed"))
                    self.assertIn("No files changed" if worker else "list_crew",events[0].text)
                finally: adapter.close(handle)
            info=next(x for x in catalog.inventory(True) if x["id"]==adapter.id)
            self.assertTrue(info["custom"])
            catalog.change(dict(action="disable",trusted=True,id=adapter.id))
            self.assertFalse(next(x for x in catalog.inventory(True) if x["id"]==adapter.id)["enabled"])
            catalog.change(dict(action="enable",trusted=True,id=adapter.id))
            self.assertIn(adapter.id,catalog)
            catalog.change(dict(action="remove",trusted=True,id=adapter.id))
            self.assertNotIn(adapter.id,catalog)

    def test_event_rejects_malformed_duplicate_and_missing_completion(self):
        code_lines=[
            b'not json\n',
            b'{"kind":"message","id":"x","text":"ok"}\n{"kind":"message","id":"x","text":"duplicate"}\n{"kind":"completed"}\n',
            b'{"kind":"message","id":"x","text":"ok"}\n',
            b'{"kind":"completed"}\n{"kind":"message","id":"x","text":"late"}\n',
            b'x'*(local_adapter.MAX_EVENT+1),
        ]
        adapter=verify(self.manifest)
        for raw in code_lines:
            with self.subTest(raw=raw[:50]):
                import sys,time
                proc=subprocess.Popen([sys.executable,"-c","import sys;sys.stdout.buffer.write("+repr(raw)+")"],
                                      stdout=subprocess.PIPE,stdin=subprocess.PIPE,stderr=subprocess.DEVNULL,start_new_session=True)
                proc.opw_deadline=time.monotonic()+5
                try:
                    with self.assertRaises(ValueError): list(adapter.events(proc))
                finally: adapter.close(proc)
