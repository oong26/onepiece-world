"""Local, opt-in usage accounting. Never executes a runtime or reads transcripts."""
import csv
import io
import json
import re
import sqlite3
import time
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# No external requests or provider billing access.

COUNTERS = ("input", "output", "cachedInput", "cacheWrite", "reasoning", "total")
COMPONENTS = ("uncachedInput", "cachedInput", "cacheWrite", "output")
MAX_COUNT = 10**12

def initialize(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS analytics_settings(workspace TEXT PRIMARY KEY, enabled INTEGER NOT NULL, days INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS usage_records(workspace TEXT NOT NULL, address TEXT NOT NULL, run TEXT NOT NULL,
        event TEXT NOT NULL, mission TEXT, task TEXT, member INTEGER, runtime TEXT NOT NULL,
        observed INTEGER NOT NULL, sample TEXT NOT NULL, rate TEXT,
        PRIMARY KEY(workspace,address,run,event));
    CREATE INDEX IF NOT EXISTS usage_scope ON usage_records(workspace,observed);
    CREATE INDEX IF NOT EXISTS analytics_mission_scope ON missions(workspace,id);
    CREATE TABLE IF NOT EXISTS analytics_rates(workspace TEXT NOT NULL, id TEXT NOT NULL, body TEXT NOT NULL,
        PRIMARY KEY(workspace,id));
    """)

def identifier(value, optional=False):
    if value is None and optional: return None
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_.:/@+-]{1,200}",value):
        raise ValueError("Invalid usage identifier")
    return value

def normalize(sample):
    if not isinstance(sample,dict) or type(sample.get("schemaVersion")) is not int or sample.get("schemaVersion") != 1:
        raise ValueError("Unsupported usage schema")
    scope=sample.get("counterScope")
    aggregation=sample.get("aggregation")
    if scope not in ("run","request","session") or aggregation not in ("delta","cumulative"):
        raise ValueError("Invalid usage counter scope")
    tokens=sample.get("tokens")
    if not isinstance(tokens,dict) or set(tokens)-set(COUNTERS): raise ValueError("Invalid token counters")
    def count(v):
        if v is not None and (type(v) is not int or not 0<=v<=MAX_COUNT):
            raise ValueError("Invalid usage count")
        return v
    tokens={k:count(tokens.get(k)) for k in COUNTERS}
    mode=sample.get("billingMode","unknown")
    if mode not in ("api","subscription","unknown"): raise ValueError("Invalid billing mode")
    semantics=sample.get("inputSemantics","unknown")
    if semantics not in ("includes-cache","excludes-cache","unknown"): raise ValueError("Invalid input semantics")
    if semantics=="includes-cache" and tokens["cachedInput"] is not None and tokens["input"] is not None and tokens["cachedInput"]>tokens["input"]:
        raise ValueError("Cached input exceeds input")
    return dict(schemaVersion=1,counterScope=scope,aggregation=aggregation,
                counterId=identifier(sample.get("counterId")), sequence=count(sample.get("sequence")),
                provider=identifier(sample.get("provider"),True), model=identifier(sample.get("model"),True),
                tokens=tokens,requestCount=count(sample.get("requestCount")),billingMode=mode,
                inputSemantics=semantics,source="runtime_reported")

def native_sample(usage, mapping, *, counter, model=None, semantics="unknown", aggregation="cumulative"):
    if not isinstance(usage,dict): return None
    values={k:usage.get(v) for k,v in mapping.items()}
    if not any(v is not None for v in values.values()): return None
    try:
        return normalize(dict(schemaVersion=1,counterScope="run",counterId=counter,aggregation=aggregation,
                              tokens=values,model=model or usage.get("model"),provider=usage.get("provider"),inputSemantics=semantics,sequence=0))
    except ValueError: return None

def settings(db, workspace):
    row=db.execute("SELECT enabled,days FROM analytics_settings WHERE workspace=?",(workspace,)).fetchone()
    return dict(enabled=bool(row[0]) if row else False,days=row[1] if row else 30)

def configure(store, workspace, q):
    if not workspace.get("persistHistory"): raise ValueError("Enable workspace history first")
    if type(q.get("enabled")) is not bool or type(q.get("days")) is not int or not 1<=q["days"]<=365:
        raise ValueError("Retention must be 1–365 days")
    if not q["enabled"] and q.get("existing") not in ("keep","delete"): raise ValueError("Choose keep or delete")
    wid=workspace["id"]
    with store.db() as db:
        db.execute("INSERT INTO analytics_settings VALUES(?,?,?) ON CONFLICT(workspace) DO UPDATE SET enabled=excluded.enabled,days=excluded.days",(wid,int(q["enabled"]),q["days"]))
        if q.get("existing")=="delete": db.execute("DELETE FROM usage_records WHERE workspace=?",(wid,))
        prune(db,wid,q["days"])
    return {"ok":True}

def prune(db,wid,days):
    db.execute("DELETE FROM usage_records WHERE workspace=? AND observed<?",(wid,int(time.time())-days*86400))

def add_rate(store,wid,q):
    rate=q.get("rate")
    if not isinstance(rate,dict): raise ValueError("Rate required")
    rid=identifier(rate.get("id")); provider=identifier(rate.get("provider")); model=identifier(rate.get("model"))
    currency=rate.get("currency")
    if not isinstance(currency,str) or not re.fullmatch("[A-Z]{3}",currency): raise ValueError("Use a three-letter currency")
    start=rate.get("effectiveFrom")
    end=rate.get("effectiveTo")
    if type(start) is not int or start<0 or (end is not None and (type(end) is not int or end<=start)): raise ValueError("Invalid effective interval")
    mode=rate.get("mode")
    if mode not in ("api","api-equivalent"): raise ValueError("Choose billing mode")
    prices=rate.get("prices")
    if not isinstance(prices,dict) or not prices or set(prices)-set(COMPONENTS): raise ValueError("Invalid rate components")
    clean={}
    for k,v in prices.items():
        try: d=Decimal(str(v))
        except (InvalidOperation,ValueError): raise ValueError("Invalid rate") from None
        if not d.is_finite() or not 0<=d<=1000000 or d.as_tuple().exponent < -9: raise ValueError("Invalid rate")
        clean[k]=str(d)
    body=dict(id=rid,provider=provider,model=model,currency=currency,effectiveFrom=start,effectiveTo=end,
              mode=mode,prices=clean,source="owner-entered",created=int(time.time()),unit="per-million-tokens")
    with store.db() as db:
        if db.execute("SELECT 1 FROM analytics_rates WHERE workspace=? AND id=?",(wid,rid)).fetchone(): raise ValueError("Rate revision already exists")
        db.execute("INSERT INTO analytics_rates VALUES(?,?,?)",(wid,rid,json.dumps(body)))
    return body

def choose_rate(db,wid,sample,observed):
    rows=[json.loads(r[0]) for r in db.execute("SELECT body FROM analytics_rates WHERE workspace=?",(wid,))]
    eligible=[r for r in rows if (r["provider"],r["model"])==(sample["provider"],sample["model"])
        and r["effectiveFrom"]<=observed and (r["effectiveTo"] is None or observed<r["effectiveTo"])
        and (r["mode"]=="api-equivalent" or sample["billingMode"]=="api")]
    if not eligible: return None
    return max(eligible,key=lambda r:(r["effectiveFrom"],r["created"],r["id"]))

def estimate(sample,rate):
    if not rate: return {"status":"unknown","amount":None}
    t=sample["tokens"]; cached=t["cachedInput"]; inp=t["input"]
    uncached=inp if sample["inputSemantics"]=="excludes-cache" else (
        inp-cached if sample["inputSemantics"]=="includes-cache" and inp is not None and cached is not None else None)
    values=dict(uncachedInput=uncached,cachedInput=cached,cacheWrite=t["cacheWrite"],output=t["output"])
    subtotal=Decimal(0); known=0; missing=[]
    for k,v in values.items():
        if v is None or (v!=0 and k not in rate["prices"]): missing.append(k); continue
        subtotal+=Decimal(v)*Decimal(rate["prices"].get(k,"0"))/Decimal(1000000); known+=1
    return dict(status="complete" if not missing else ("partial" if known else "unknown"),
                amount=str(subtotal) if known else None,missing=missing,currency=rate["currency"],
                rateCardId=rate["id"],mode=rate["mode"])

def capture(store,addr,run,mission,runtime,event,sample,namespace="0"):
    """Separate transaction; failure never blocks mission execution."""
    try:
        s=normalize(sample)
        event=identifier(namespace)+":"+identifier(event)
        s["counterId"]=identifier(namespace)+":"+s["counterId"]
        with store.db() as db:
            if not db.in_transaction: db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT workspace,worker FROM conversations WHERE address=?",(addr,)).fetchone()
            if not row: return
            wid,member=row
            config_row=db.execute("SELECT body FROM state WHERE id=1").fetchone()
            cfg=json.loads(config_row[0]) if config_row else {}
            w=next((w for w in cfg.get("spaces",[]) if w["id"]==wid),{})
            prefs=settings(db,wid)
            if not w.get("persistHistory") or not prefs["enabled"]: return
            task=db.execute("SELECT id,parent FROM missions WHERE id=? AND workspace=?",(mission,wid)).fetchone()
            if not task: return
            observed=int(time.time())
            rate=choose_rate(db,wid,s,observed)
            # Unattributable session counters are not assigned to a task or member.
            root=(task[1] or task[0]) if s["counterScope"]!="session" else None
            db.execute("INSERT OR IGNORE INTO usage_records VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (wid,addr,run,event,root,task[0] if task[1] and root else None,member if root else None,runtime,observed,json.dumps(s),json.dumps(rate) if rate else None))
    except (ValueError,TypeError,sqlite3.Error,KeyError,OverflowError):
        return

def project(rows):
    """Cumulative groups use the latest ordered sample; mixed modes are unknown.
    A newer sequence may explicitly correct an earlier sample. No inference of reset."""
    groups={}
    for r in rows:
        s=r["sample"]; key=(r["address"],None if s["counterScope"]=="session" else r["run"],s["counterScope"],s["counterId"])
        groups.setdefault(key,[]).append(r)
    result=[]
    for group in groups.values():
        modes={r["sample"]["aggregation"] for r in group}
        if modes=={"delta"}:
            distinct={r["event"]:r for r in group}
            result.extend(distinct.values()); continue
        if modes=={"cumulative"}:
            seq=[r["sample"]["sequence"] for r in group]
            if all(v is not None for v in seq) and len(set(seq))==len(seq):
                result.append(max(group,key=lambda r:r["sample"]["sequence"])); continue
            if len(group)==1: result.extend(group); continue
        r=dict(group[-1]); s=dict(r["sample"]); s["tokens"]={k:None for k in COUNTERS}; s["requestCount"]=None
        r["sample"]=s; r["conflict"]=True; result.append(r)
    return result

def summary(store,wid,q):
    start=int(q.get("start",0)); end=int(q.get("end",time.time()+1)); offset=int(q.get("offset",0))
    if start<0 or end<=start or not 0<=offset<=1000000: raise ValueError("Invalid report window")
    tz=q.get("timezone","UTC")
    try: zone=ZoneInfo(tz)
    except (ZoneInfoNotFoundError,ValueError): raise ValueError("Invalid timezone") from None
    group=q.get("group","runtime")
    if group not in ("runtime","model","member","mission","workspace","date"): raise ValueError("Invalid grouping")
    with store.db() as db:
        prefs=settings(db,wid)
        prune(db,wid,prefs["days"])
    with store.db() as db:
        db.row_factory=sqlite3.Row
        rows=[]
        for v in db.execute("SELECT * FROM usage_records WHERE workspace=? ORDER BY observed,event LIMIT 100001",(wid,)):
            r=dict(v); r["sample"]=json.loads(r["sample"]); r["rate"]=json.loads(r["rate"]) if r["rate"] else None; rows.append(r)
        capped=len(rows)>100000
        rows=project(rows[:100000])
        rows=[r for r in rows if start<=r["observed"]<end and (not q.get("mission") or r["mission"]==q["mission"])]
        totals={}; costs={}
        for r in rows:
            s=r["sample"]; r["estimate"]=estimate(s,r["rate"])
            r["date"]=datetime.fromtimestamp(r["observed"],zone).date().isoformat()
            key=str(s.get("model") if group=="model" else r.get(group)) if group!="date" else r["date"]
            key=key if key!="None" else "Unattributed / unknown"
            bucket=totals.setdefault(key,{"key":key,"records":0,"tokens":{k:None for k in COUNTERS},"missing":{k:0 for k in COUNTERS}})
            bucket["records"]+=1
            for k,v in s["tokens"].items():
                if v is None: bucket["missing"][k]+=1
                else: bucket["tokens"][k]=(bucket["tokens"][k] or 0)+v
            e=r["estimate"]
            if e["amount"] is not None:
                k=e["currency"]+" "+e["mode"]; costs[k]=costs.get(k,Decimal(0))+Decimal(e["amount"])
            r.pop("rate")
        # Whitelisted metadata only, never body, prompt, note or filesystem path.
        timings=[]
        for r in db.execute("""SELECT m.id,m.parent,m.status,m.worker,m.created,
              (SELECT MIN(created) FROM mission_events WHERE mission=m.id AND status='queued') AS queued,
              (SELECT MIN(created) FROM mission_events WHERE mission=m.id AND status='running') AS started,
              (SELECT MAX(created) FROM mission_events WHERE mission=m.id AND status IN ('review','failed','canceled','completed')) AS ended,
              (SELECT MAX(created) FROM mission_events WHERE mission=m.id AND status='review') AS review,
              (SELECT MAX(created) FROM mission_events WHERE mission=m.id AND status='completed') AS accepted,
              (SELECT SUM(resolved-created) FROM decisions WHERE mission=m.id AND resolved IS NOT NULL) AS approvalWait,
              m.attempt FROM missions m WHERE m.workspace=? AND m.created<? AND (? IS NULL OR m.id=? OR m.parent=?)
              ORDER BY m.created DESC LIMIT 100""",(wid,end,q.get("mission"),q.get("mission"),q.get("mission"))):
            r=dict(r)
            def elapsed(a,b):
                return b-a if a is not None and b is not None and b>=a else None
            # Multiple attempts cannot be measured from first/last timestamps reliably.
            r["queueSeconds"]=elapsed(r["queued"],r["started"]) if r["attempt"]<=1 else None
            r["runSeconds"]=elapsed(r["started"],r["ended"]) if r["attempt"]<=1 and r["status"] in ("review","completed","failed","canceled") else None
            r["reviewSeconds"]=elapsed(r["review"],r["accepted"]) if r["attempt"]<=1 else None
            r["missionElapsed"]=elapsed(r["created"],r["ended"] if r["status"] in ("completed","failed","canceled") else int(time.time())) if not r["parent"] else None
            timings.append(r)
        timeline=[dict(r) for r in db.execute("""SELECT * FROM (
            SELECT e.created AS at,'mission' AS kind,e.status AS status,m.id AS task,coalesce(m.parent,m.id) AS mission,m.worker AS member,NULL AS runtime,NULL AS run
            FROM mission_events e JOIN missions m ON m.id=e.mission WHERE m.workspace=?
            UNION ALL SELECT e.created,'runtime',e.kind,NULL,coalesce(m.parent,m.id),c.worker,e.runtime,e.run
            FROM runtime_events e JOIN conversations c ON c.address=e.address LEFT JOIN missions m ON e.mission=m.id
            WHERE c.workspace=? AND e.kind IN ('started','completed','error','canceled','tool','tools_ready')
            UNION ALL SELECT a.created,'handover',a.action,NULL,m.id,m.worker,NULL,NULL FROM captain_audit a JOIN missions m ON m.id=a.mission WHERE m.workspace=?
            UNION ALL SELECT d.created,'approval',d.status,m.id,coalesce(m.parent,m.id),m.worker,NULL,NULL FROM decisions d JOIN missions m ON m.id=d.mission WHERE m.workspace=?
            ) WHERE at>=? AND at<? AND (? IS NULL OR mission=?) ORDER BY at DESC LIMIT 101 OFFSET ?""",(wid,wid,wid,wid,start,end,q.get("mission"),q.get("mission"),offset))]
        runs=[dict(r) for r in db.execute("""SELECT e.run,e.address,e.runtime,c.worker AS member,MAX(e.created) AS lastEvent,
            MIN(CASE WHEN e.kind='started' THEN e.created END) AS started,
            MAX(CASE WHEN e.kind IN ('completed','error','canceled') THEN e.created END) AS ended,
            MAX(CASE WHEN e.kind='error' THEN 1 ELSE 0 END) AS failed
            FROM runtime_events e JOIN conversations c ON c.address=e.address WHERE c.workspace=? GROUP BY e.address,e.run
            ORDER BY lastEvent DESC LIMIT 100""",(wid,))]
        for r in runs: r["duration"]=r["ended"]-r["started"] if r["ended"] is not None and r["started"] is not None else None
        rates=[json.loads(r[0]) for r in db.execute("SELECT body FROM analytics_rates WHERE workspace=? ORDER BY id",(wid,))]
        statuses=[dict(r) for r in db.execute("SELECT status,count(*) AS count FROM missions WHERE workspace=? GROUP BY status",(wid,))]
    known={(r["address"],r["run"]) for r in rows}
    return dict(schemaVersion=1,timezone=tz,exportedAt=int(time.time()),settings=prefs,group=group,
                groups=list(totals.values()),costs={k:str(v) for k,v in costs.items()},rates=rates,
                coverage=dict(records=len(rows),observedRuns=len(known),recentRunsWithoutUsage=sum((r["address"],r["run"]) not in known for r in runs),partial=True,truncated=capped),
                usage=rows[offset:offset+100],moreUsage=len(rows)>offset+100,timeline=timeline[:100],moreTimeline=len(timeline)>100,
                runs=runs,statuses=statuses,timings=timings,projection="bounded local replay",units="tokens; currency per million tokens")

def csv_export(report):
    out=io.StringIO(); writer=csv.writer(out)
    def safe(v):
        v="" if v is None else str(v)
        return "'"+v if v.lstrip().startswith(("=","+","-","@","\t","\r","\n")) else v
    writer.writerow(["schema","timezone","workspace","mission","task","member","runtime","model","observed UTC","source","counter","input","output","cached input","cache write","reasoning","total","estimate","currency","rate revision","coverage"])
    for r in report["usage"]:
        s=r["sample"]; e=r["estimate"]
        writer.writerow(map(safe,[1,report["timezone"],r["workspace"],r["mission"],r["task"],r["member"],r["runtime"],s["model"],datetime.fromtimestamp(r["observed"],timezone.utc).isoformat(),s["source"],s["counterId"],*[s["tokens"][k] for k in COUNTERS],e["amount"],e.get("currency"),e.get("rateCardId"),e["status"]]))
    return out.getvalue()
