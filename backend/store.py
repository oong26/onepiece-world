import json, os, sqlite3, threading, uuid, time
from pathlib import Path
from contextlib import contextmanager
class Conflict(ValueError): pass
def revoke_automatic_approvals(db,workspace):
    """Revoke unlaunched policy approvals and restore the normal Owner gate."""
    rows=db.execute("""SELECT m.id,d.id,d.scope FROM missions m JOIN decisions d ON d.mission=m.id
        WHERE m.workspace=? AND m.status IN ('queued','blocked') AND d.action='worker_launch'
        AND d.status='auto_approve' AND d.rowid=(SELECT MAX(rowid) FROM decisions
        WHERE mission=m.id AND action='worker_launch')""",(workspace,)).fetchall()
    for mission,decision,scope in rows:
        db.execute("UPDATE decisions SET status='auto_revoked' WHERE id=?",(decision,))
        db.execute("INSERT INTO decisions VALUES(?,?,?,?,'pending',?,NULL)",
                   (uuid.uuid4().hex,mission,"worker_launch",scope,int(time.time())))
        db.execute("UPDATE missions SET status='approval' WHERE id=?",(mission,))
class Store:
    def __init__(self, path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.lock=threading.RLock()
        self.local=threading.local()
        with self.db() as db:
            version=db.execute("PRAGMA user_version").fetchone()[0]
            if version>2:raise Conflict("Database requires a newer Onepiece World version")
            if version == 1:
                # Never overwrite a previous recovery point, including on migration retry.
                dest = self.path.with_name(self.path.name+".v1-"+uuid.uuid4().hex+".bak")
                os.close(os.open(dest,os.O_CREAT | os.O_EXCL | os.O_WRONLY,0o600))
                with sqlite3.connect(dest) as target:
                    db.backup(target)
                    if (target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                            or target.execute("PRAGMA user_version").fetchone()[0] != 1):
                        raise Conflict("Unable to verify v1 recovery copy")
            migrate=db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='conversations'").fetchone() is None
            db.executescript("""
            CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS bindings (workspace TEXT, repo TEXT, worker INTEGER, address TEXT UNIQUE, PRIMARY KEY(workspace,repo,worker));
            CREATE TABLE IF NOT EXISTS conversations (address TEXT PRIMARY KEY, workspace TEXT NOT NULL, repo TEXT NOT NULL, worker INTEGER NOT NULL, title TEXT NOT NULL, created INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS conversations_scope ON conversations(workspace,repo,worker);
            CREATE TABLE IF NOT EXISTS missions (id TEXT PRIMARY KEY, workspace TEXT, repo TEXT, worker INTEGER, title TEXT, prompt TEXT, status TEXT, created INTEGER, note TEXT);
            """)
            if migrate:db.execute("INSERT OR IGNORE INTO conversations(address,workspace,repo,worker,title,created) SELECT address,workspace,repo,worker,'Existing conversation',? FROM bindings",(int(time.time()),))
            cols={r[1] for r in db.execute("PRAGMA table_info(conversations)")}
            for col in ("runtime","model"):
                if col not in cols:db.execute("ALTER TABLE conversations ADD COLUMN "+col+" TEXT")
            columns={r[1] for r in db.execute("PRAGMA table_info(missions)")}
            for name, declaration in {
                "kind":"TEXT", "parent":"TEXT", "request_key":"TEXT", "criteria":"TEXT",
                "depends":"TEXT", "address":"TEXT", "snapshot":"TEXT", "directory":"TEXT",
                "attempt":"INTEGER DEFAULT 0", "notification":"TEXT"
            }.items():
                if name not in columns:
                    db.execute(f"ALTER TABLE missions ADD COLUMN {name} {declaration}")
            db.executescript("""
                CREATE UNIQUE INDEX IF NOT EXISTS mission_request_key ON missions(parent,request_key);
                CREATE TABLE IF NOT EXISTS mission_events (
                    seq INTEGER PRIMARY KEY, mission TEXT NOT NULL, status TEXT NOT NULL, created INTEGER NOT NULL);
                CREATE INDEX IF NOT EXISTS mission_event_lookup ON mission_events(mission,seq);
                CREATE TRIGGER IF NOT EXISTS mission_created AFTER INSERT ON missions BEGIN
                    INSERT INTO mission_events(mission,status,created) VALUES(new.id,new.status,strftime('%s','now'));
                END;
                CREATE TRIGGER IF NOT EXISTS mission_updated AFTER UPDATE OF status ON missions
                WHEN new.status != old.status BEGIN
                    INSERT INTO mission_events(mission,status,created) VALUES(new.id,new.status,strftime('%s','now'));
                END;
                CREATE TRIGGER IF NOT EXISTS mission_removed AFTER DELETE ON missions BEGIN
                    DELETE FROM mission_events WHERE mission=old.id;
                END;
                CREATE TABLE IF NOT EXISTS mission_retries (
                    mission TEXT, request_key TEXT, PRIMARY KEY(mission,request_key));
                CREATE TABLE IF NOT EXISTS worker_sessions (
                    token_hash TEXT PRIMARY KEY, mission TEXT UNIQUE NOT NULL);
                CREATE TRIGGER IF NOT EXISTS worker_session_removed AFTER DELETE ON missions BEGIN
                    DELETE FROM worker_sessions WHERE mission=old.id;
                    DELETE FROM mission_retries WHERE mission=old.id;
                END;
                CREATE TABLE IF NOT EXISTS captain_sessions (
                    token_hash TEXT PRIMARY KEY, address TEXT UNIQUE, workspace TEXT, repo TEXT, fingerprint TEXT);
                CREATE TRIGGER IF NOT EXISTS captain_forgotten AFTER DELETE ON conversations BEGIN
                    DELETE FROM captain_sessions WHERE address=old.address;
                END;
            """)
            if version==0:
                db.execute("BEGIN IMMEDIATE")
                db.execute("""CREATE TABLE managed_sessions (
                    address TEXT PRIMARY KEY REFERENCES conversations(address) ON DELETE CASCADE,
                    directory TEXT NOT NULL, member TEXT NOT NULL)""")
                db.execute("""CREATE TABLE runtime_events (
                    seq INTEGER PRIMARY KEY, address TEXT NOT NULL REFERENCES conversations(address) ON DELETE CASCADE,
                    run TEXT NOT NULL, mission TEXT, runtime TEXT NOT NULL, kind TEXT NOT NULL,
                    identity TEXT NOT NULL, body TEXT NOT NULL, created INTEGER NOT NULL,
                    UNIQUE(address,run,identity))""")
                db.execute("CREATE INDEX runtime_replay ON runtime_events(address,seq)")
                db.execute("""CREATE TABLE decisions (
                    id TEXT PRIMARY KEY, mission TEXT NOT NULL REFERENCES missions(id) ON DELETE CASCADE,
                    action TEXT NOT NULL, scope TEXT NOT NULL, status TEXT NOT NULL, created INTEGER NOT NULL,
                    resolved INTEGER)""")
                db.execute("PRAGMA user_version=1")
            for table,required in (("managed_sessions",{"address","directory","member"}),
                                   ("runtime_events",{"seq","address","run","mission","runtime","kind","identity","body","created"}),
                                   ("decisions",{"id","mission","action","scope","status","created","resolved"})):
                if not required.issubset(row[1] for row in db.execute("PRAGMA table_info("+table+")")):
                    raise Conflict("Invalid database schema: "+table)
            if version < 2:
                from .handover import migrate
                if not db.in_transaction:
                    db.execute("BEGIN IMMEDIATE")
                if db.execute("PRAGMA user_version").fetchone()[0] < 2:
                    migrate(db)
            # Repair the deletion trigger in existing v2 databases.
            trigger = db.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='forget_transfer'").fetchone()
            if trigger and "captain_audit" in trigger[0]:
                if not db.in_transaction:
                    db.execute("BEGIN IMMEDIATE")
                db.execute("DROP TRIGGER forget_transfer")
                db.execute("""CREATE TRIGGER forget_transfer AFTER DELETE ON missions BEGIN
                    DELETE FROM transfers WHERE mission=old.id;
                END""")
        from .monitoring import initialize
        with self.db() as db: initialize(db)
        os.chmod(self.path,0o600)

    @contextmanager
    def atomic(self):
        # Reuse the writer for nested dispatcher reads and writes on this thread.
        with self.lock, self.db() as db:
            if db.in_transaction:
                yield db
                return
            db.execute("BEGIN IMMEDIATE")
            self.local.writer=db
            try:
                yield db
            finally:
                del self.local.writer

    @contextmanager
    def db(self):
        writer=getattr(self.local,"writer",None)
        if writer is not None:
            factory=writer.row_factory
            try:
                yield writer
            finally:
                writer.row_factory=factory
            return
        db=sqlite3.connect(self.path,timeout=10)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            with db: yield db
        finally: db.close()
    def get(self):
        with self.db() as db:
            row=db.execute("SELECT revision,body FROM state WHERE id=1").fetchone()
        return {"revision":row[0],"config":json.loads(row[1])} if row else {"revision":0,"config":None}
    def put(self, config, revision):
        with self.lock,self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            current=db.execute("SELECT revision FROM state WHERE id=1").fetchone()
            if revision!=(current[0] if current else 0): raise Conflict("Configuration changed in another tab. Reload before editing.")
            # Remove credentials-free mapping records when their workspace/repo
            # disappears; never end an existing terminal automatically.
            existing={w["id"]:w for w in config["spaces"]}
            for wid,runtime in db.execute("""SELECT m.workspace,c.runtime FROM missions m JOIN conversations c
                    ON c.address=m.address WHERE m.kind='request' AND m.status NOT IN
                    ('completed','failed','canceled') AND c.runtime IN (SELECT id FROM adapters)"""):
                if runtime not in existing.get(wid,{}).get("allowed",[]):
                    raise Conflict("Finish active custom Captain missions before changing runtime policy.")
            for wid,rid,worker in db.execute("SELECT workspace,repo,worker FROM bindings").fetchall():
                w=existing.get(wid)
                if not w or not any(r["id"]==rid for r in w["repositories"]):
                    db.execute("DELETE FROM bindings WHERE workspace=? AND repo=? AND worker=?",(wid,rid,worker))
            for wid,rid in db.execute("SELECT DISTINCT workspace,repo FROM missions WHERE kind IS NOT NULL AND status NOT IN ('completed','failed','canceled')"):
                w=existing.get(wid)
                if not w or not any(r["id"]==rid for r in w["repositories"]):
                    raise Conflict("Finish or cancel active missions before removing their repository.")
            for addr,wid,rid,worker in db.execute("SELECT address,workspace,repo,worker FROM conversations").fetchall():
                w=existing.get(wid)
                if not w or not any(r["id"]==rid for r in w["repositories"]):
                    db.execute("DELETE FROM conversations WHERE address=?",(addr,))
            for wid, in db.execute("SELECT DISTINCT workspace FROM missions").fetchall():
                if wid not in existing or not existing[wid].get("persistHistory"):
                    if db.execute("SELECT 1 FROM missions WHERE workspace=? AND kind IS NOT NULL AND status NOT IN ('completed','canceled','failed')",(wid,)).fetchone():
                        raise Conflict("Finish or cancel active crew assignments before removing their history.")
                    db.execute("DELETE FROM missions WHERE workspace=?",(wid,))
            for wid,w in existing.items():
                if w.get("autoDispatch") is not True or w.get("archived") or not w.get("persistHistory"):
                    revoke_automatic_approvals(db,wid)
                if not w.get("persistHistory"):
                    db.execute("DELETE FROM runtime_events WHERE address IN (SELECT address FROM conversations WHERE workspace=?)",(wid,))
            for wid, in db.execute("SELECT workspace FROM analytics_settings").fetchall():
                if wid not in existing or not existing[wid].get("persistHistory"):
                    db.execute("DELETE FROM usage_records WHERE workspace=?",(wid,))
                    db.execute("DELETE FROM analytics_settings WHERE workspace=?",(wid,))
                    db.execute("DELETE FROM analytics_rates WHERE workspace=?",(wid,))
            rev=revision+1
            db.execute("INSERT INTO state VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET revision=excluded.revision,body=excluded.body",(rev,json.dumps(config)))
        return rev
    def binding(self,key):
        with self.db() as db:
            row=db.execute("SELECT address FROM bindings WHERE workspace=? AND repo=? AND worker=?",key).fetchone()
        return row[0] if row else None
    def conversations(self,key):
        with self.db() as db:
            db.row_factory=sqlite3.Row
            return [dict(r) for r in db.execute("SELECT address,title,created,runtime,model FROM conversations WHERE workspace=? AND repo=? AND worker=? ORDER BY created DESC,rowid DESC",key)]
    def all_conversations(self):
        with self.db() as db:
            db.row_factory=sqlite3.Row
            return [dict(r) for r in db.execute("SELECT c.*,CASE WHEN b.address=c.address THEN 1 ELSE 0 END AS active FROM conversations c LEFT JOIN bindings b ON c.workspace=b.workspace AND c.repo=b.repo AND c.worker=b.worker ORDER BY c.created DESC,c.rowid DESC")]
    def owns(self,key,addr):
        with self.db() as db:
            return db.execute("SELECT 1 FROM conversations WHERE workspace=? AND repo=? AND worker=? AND address=?",(*key,addr)).fetchone() is not None
    def bind(self,key,addr,title=None,runtime=None,model=None):
        with self.lock,self.db() as db:
            if addr is None: db.execute("DELETE FROM bindings WHERE workspace=? AND repo=? AND worker=?",key);return
            other=db.execute("SELECT workspace,repo,worker FROM conversations WHERE address=?",(addr,)).fetchone()
            if other is not None and other!=key:raise Conflict("Terminal belongs to another worker or project.")
            db.execute("INSERT OR IGNORE INTO conversations(address,workspace,repo,worker,title,created,runtime,model) VALUES(?,?,?,?,?,?,?,?)",(addr,*key,title or "Conversation "+addr,int(time.time()),runtime,model))
            db.execute("INSERT INTO bindings VALUES(?,?,?,?) ON CONFLICT(workspace,repo,worker) DO UPDATE SET address=excluded.address",(*key,addr))
    def event(self,addr,run,mission,runtime,kind,identity,body):
        with self.db() as db:
            db.execute("""INSERT INTO runtime_events(address,run,mission,runtime,kind,identity,body,created)
                          VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(address,run,identity) DO NOTHING""",
                       (addr,run,mission,runtime,kind,identity,body,int(time.time())))

    def replay(self,addr,after):
        with self.db() as db:
            db.row_factory=sqlite3.Row
            return [dict(row) for row in db.execute("""SELECT seq,run,mission,runtime,kind,body,created
                FROM runtime_events WHERE address=? AND seq>? ORDER BY seq LIMIT 100""",(addr,after))]

    def rename(self,key,addr,title):
        with self.lock,self.db() as db:
            if db.execute("UPDATE conversations SET title=? WHERE workspace=? AND repo=? AND worker=? AND address=?",(title,*key,addr)).rowcount!=1:raise Conflict("Conversation not found")
    def forget(self,key,addr):
        with self.lock,self.db() as db:
            db.execute("DELETE FROM bindings WHERE workspace=? AND repo=? AND worker=? AND address=?",(*key,addr))
            db.execute("DELETE FROM conversations WHERE workspace=? AND repo=? AND worker=? AND address=?",(*key,addr))
    def missions(self,workspace):
        with self.db() as db:
            db.row_factory=sqlite3.Row
            missions={r["id"]:dict(r) for r in db.execute("""SELECT m.*,c.runtime,c.model FROM missions m
                LEFT JOIN conversations c ON c.address=m.address AND c.workspace=m.workspace AND c.repo=m.repo
                WHERE m.workspace=? ORDER BY m.created DESC,m.rowid DESC""",(workspace,))}
            for event in db.execute("SELECT e.* FROM mission_events e JOIN missions m ON m.id=e.mission WHERE m.workspace=? ORDER BY e.seq",(workspace,)):
                missions[event["mission"]].setdefault("events",[]).append({"status":event["status"],"created":event["created"]})
            for decision in db.execute("""SELECT d.* FROM decisions d JOIN missions m ON m.id=d.mission
                                        WHERE m.workspace=? ORDER BY d.created,d.rowid""",(workspace,)):
                missions[decision["mission"]].setdefault("decisions",[]).append(dict(decision))
            for row in db.execute("""SELECT t.id,t.mission,t.source,t.address,t.status,t.epoch,t.created,
                    t.target FROM transfers t JOIN missions m ON m.id=t.mission
                    WHERE m.workspace=? ORDER BY t.rowid""",(workspace,)):
                item = dict(row)
                target = json.loads(item.pop("target"))
                item.update(runtime=target["runtime"],model=target["model"])
                missions[row["mission"]].setdefault("transfers",[]).append(item)
            return list(missions.values())
    def create_mission(self,key,title,prompt):
        id=uuid.uuid4().hex
        with self.db() as db: db.execute("INSERT INTO missions(id,workspace,repo,worker,title,prompt,status,created,note) VALUES(?,?,?,?,?,?,?,?,?)",(id,*key,title,prompt,"queued",int(time.time()),""))
        return id
    def mission(self,id):
        with self.db() as db:
            db.row_factory=sqlite3.Row
            row=db.execute("SELECT * FROM missions WHERE id=?",(id,)).fetchone()
        return dict(row) if row else None
    def transition(self,id,old,new,note=""):
        with self.lock,self.db() as db:
            if db.execute("UPDATE missions SET status=?,note=? WHERE id=? AND status=?",(new,note,id,old)).rowcount!=1:raise Conflict("Mission changed; refresh")
    def backup(self,dest):
        with sqlite3.connect(dest) as target,self.db() as source: source.backup(target)
        os.chmod(dest,0o600)
