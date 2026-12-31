import json, os, sqlite3, threading, uuid, time
from pathlib import Path
from contextlib import contextmanager
class Conflict(ValueError): pass
class Store:
    def __init__(self, path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.lock=threading.RLock()
        with self.db() as db:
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
        os.chmod(self.path,0o600)
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=10)
        try:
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
            for wid,rid,worker in db.execute("SELECT workspace,repo,worker FROM bindings").fetchall():
                w=existing.get(wid)
                if not w or not any(r["id"]==rid for r in w["repositories"]):
                    db.execute("DELETE FROM bindings WHERE workspace=? AND repo=? AND worker=?",(wid,rid,worker))
            for addr,wid,rid,worker in db.execute("SELECT address,workspace,repo,worker FROM conversations").fetchall():
                w=existing.get(wid)
                if not w or not any(r["id"]==rid for r in w["repositories"]):
                    db.execute("DELETE FROM conversations WHERE address=?",(addr,))
            for wid, in db.execute("SELECT DISTINCT workspace FROM missions").fetchall():
                if wid not in existing or not existing[wid].get("persistHistory"):
                    if db.execute("SELECT 1 FROM missions WHERE workspace=? AND kind IS NOT NULL AND status NOT IN ('completed','canceled','failed')",(wid,)).fetchone():
                        raise Conflict("Finish or cancel active crew assignments before removing their history.")
                    db.execute("DELETE FROM missions WHERE workspace=?",(wid,))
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
            missions={r["id"]:dict(r) for r in db.execute("SELECT * FROM missions WHERE workspace=? ORDER BY created DESC,rowid DESC",(workspace,))}
            for event in db.execute("SELECT e.* FROM mission_events e JOIN missions m ON m.id=e.mission WHERE m.workspace=? ORDER BY e.seq",(workspace,)):
                missions[event["mission"]].setdefault("events",[]).append({"status":event["status"],"created":event["created"]})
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
