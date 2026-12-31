import json
import tempfile
import time
import unittest
from pathlib import Path
from backend.store import Store
from backend.monitoring import normalize, configure, capture, summary, add_rate, estimate, project, csv_export
from backend.runtimes import RUNTIMES
from test_backend import config

def sample(**changes):
    s=dict(schemaVersion=1,counterScope="run",counterId="turn",aggregation="cumulative",sequence=0,
           provider="fixture",model="test-model",billingMode="api",inputSemantics="includes-cache",
           tokens=dict(input=150000,cachedInput=50000,output=20000,cacheWrite=0,reasoning=1000))
    return {**s,**changes}

class MonitoringTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"db";self.store=Store(self.path)
        self.cfg=config(self.path.parent);self.w=self.cfg["spaces"][0]
        self.store.put(self.cfg,0)
        self.store.bind(("office","repo",0),"session",runtime="codex")
        self.mission=self.store.create_mission(("office","repo",0),"Secret title","SECRET PROMPT")
    def enable(self): configure(self.store,self.w,dict(enabled=True,days=30))
    def report(self,**q):return summary(self.store,"office",q)
    def send(self,event="e",data=None):
        capture(self.store,"session","run",self.mission,"codex",event,data or sample())
    def test_opt_in_and_restart_dedup(self):
        self.send();self.assertEqual(self.report()["coverage"]["records"],0)
        self.enable();self.send();self.send()
        self.store=Store(self.path)
        self.send()
        r=self.report();self.assertEqual(r["coverage"]["records"],1)
        self.assertEqual(r["groups"][0]["tokens"]["input"],150000)
        self.assertNotIn("SECRET PROMPT",json.dumps(r))
        configure(self.store,self.w,dict(enabled=False,days=30,existing="delete"))
        self.send("new");self.assertEqual(self.report()["coverage"]["records"],0)
        self.enable();self.assertEqual(self.report()["coverage"]["records"],0)
    def test_cumulative_correction_and_conflict(self):
        self.enable();self.send("first");self.send("later",sample(sequence=2,tokens={"input":10}))
        self.send("out-of-order",sample(sequence=1,tokens={"input":20}))
        self.assertEqual(self.report()["groups"][0]["tokens"]["input"],10)
        self.send("conflict",sample(sequence=2,tokens={"input":123}))
        self.assertIsNone(self.report()["groups"][0]["tokens"]["input"])
    def test_rates_revision_locked_and_decimal(self):
        self.enable()
        rate=dict(id="v1",provider="fixture",model="test-model",currency="USD",effectiveFrom=0,
                 mode="api",prices={"uncachedInput":"2","cachedInput":"0.5","output":"8"})
        add_rate(self.store,"office",{"rate":rate});self.send()
        self.assertEqual(self.report()["costs"]["USD api"],"0.385")
        add_rate(self.store,"office",{"rate":{**rate,"id":"v2","effectiveFrom":1,"prices":{"uncachedInput":"100"}}})
        self.assertEqual(self.report()["costs"]["USD api"],"0.385")
        self.assertEqual(estimate(normalize(sample()),None)["status"],"unknown")
        with self.assertRaises(ValueError): add_rate(self.store,"office",{"rate":rate})
    def test_scope_filters_and_redaction(self):
        self.enable();self.send()
        self.assertEqual(summary(self.store,"other",{})["usage"],[])
        self.assertEqual(self.report(mission="not-mine")["usage"],[])
        self.assertEqual(self.report(start=int(time.time())+10,end=int(time.time())+200)["usage"],[])
        report=self.report();report["usage"][0]["sample"]["model"]="=1+1"
        self.assertIn("'=1+1",csv_export(report))
    def test_malformed_usage_and_history_disabled(self):
        self.enable();self.send(data=sample(tokens={"input":-1}));self.send(data=sample(tokens={"input":True}))
        self.assertEqual(self.report()["usage"],[])
        self.send();self.cfg["spaces"][0]["persistHistory"]=False;self.store.put(self.cfg,1)
        self.assertEqual(self.report()["usage"],[])
    def test_native_fixtures(self):
        cases=[("claude",{"type":"result","usage":{"input_tokens":12,"output_tokens":3}}),
               ("codex",{"type":"turn.completed","usage":{"input_tokens":12,"output_tokens":3}}),
               ("opencode",{"type":"step_finish","part":{"id":"p","tokens":{"input":12,"output":3}}})]
        for runtime,event in cases:
            events=list(RUNTIMES[runtime].translate(event)); self.assertEqual(events[0].kind,"usage")
            self.assertEqual(events[0].usage["tokens"]["input"],12)
            self.assertIsNone(events[0].usage["provider"])
            self.assertEqual(events[-1].kind,"completed")
        self.assertEqual([e.kind for e in RUNTIMES["codex"].translate({"type":"turn.completed"})],["completed"])
