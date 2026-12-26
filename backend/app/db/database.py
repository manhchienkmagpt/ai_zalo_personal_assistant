import sqlite3
from contextlib import contextmanager
from pathlib import Path

from app.db.models import Fact, stamp
from app.memory.embeddings import embed, fold
from app.memory.pii_guard import clean

DDL = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS documents(
 id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,source_type TEXT,raw_path TEXT,
 summary TEXT,created_at TEXT,demo INTEGER,hash TEXT,UNIQUE(hash,demo));
CREATE TABLE IF NOT EXISTS memories(
 id INTEGER PRIMARY KEY AUTOINCREMENT,content TEXT NOT NULL,memory_type TEXT,
 source TEXT,document_id INTEGER REFERENCES documents ON DELETE CASCADE,
 occurred_at TEXT,ingested_at TEXT,valid_from TEXT,valid_until TEXT,
 superseded_by_id INTEGER REFERENCES memories ON DELETE SET NULL, topic TEXT,
 importance REAL,retention_score REAL DEFAULT 1,access_count INTEGER DEFAULT 0,
 embedding BLOB,encoder TEXT,demo INTEGER);
CREATE INDEX IF NOT EXISTS evolution ON memories(topic,demo,occurred_at);
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(content, tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS clean_search AFTER DELETE ON memories BEGIN
 DELETE FROM search WHERE rowid=old.id;
END;
CREATE TABLE IF NOT EXISTS entities(id INTEGER PRIMARY KEY,name TEXT,kind TEXT,key TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS mentions(
 memory_id INTEGER REFERENCES memories ON DELETE CASCADE,entity_id INTEGER REFERENCES entities,
 PRIMARY KEY(memory_id,entity_id));
CREATE TABLE IF NOT EXISTS relations(
 memory_id INTEGER REFERENCES memories ON DELETE CASCADE,source INTEGER REFERENCES entities,
 target INTEGER REFERENCES entities,relation TEXT, PRIMARY KEY(memory_id,source,target,relation));
CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY,user_id INTEGER,due TEXT,text TEXT);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY,channel TEXT,text TEXT,answer TEXT,created_at TEXT);
CREATE TABLE IF NOT EXISTS citations(message_id INTEGER REFERENCES messages ON DELETE CASCADE,
 memory_id INTEGER REFERENCES memories ON DELETE CASCADE,PRIMARY KEY(message_id,memory_id));
"""


def public(row):
    return {
        k: v for k, v in dict(row).items() if k not in {"embedding", "encoder", "hash", "raw_path"}
    }


class Store:
    def __init__(self, folder, encoder=""):
        self.folder = Path(folder)
        self.vault = self.folder / "vault"
        self.vault.mkdir(exist_ok=True, parents=True)
        self.encoder = encoder
        with self.connect() as db:
            db.executescript(DDL)
            for r in db.execute(
                "SELECT id,content FROM memories WHERE encoder<>?", (encoder,)
            ).fetchall():
                db.execute(
                    "UPDATE memories SET encoder=?,embedding=? WHERE id=?",
                    (encoder, embed(r["content"], encoder).tobytes(), r["id"]),
                )

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.folder / "memory.db", timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                if write:
                    db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    def rows(self, sql, args=()):
        with self.connect() as db:
            return [public(r) for r in db.execute(sql, args)]

    @staticmethod
    def relink(db, topic, demo):
        if not topic:
            return
        rows = db.execute(
            "SELECT id,occurred_at FROM memories WHERE topic=? AND demo=? ORDER BY occurred_at,id",
            (topic, demo),
        ).fetchall()
        for i, r in enumerate(rows):
            nxt = rows[i + 1] if i + 1 < len(rows) else None
            db.execute(
                "UPDATE memories SET valid_until=?,superseded_by_id=? WHERE id=?",
                (nxt and nxt["occurred_at"], nxt and nxt["id"], r["id"]),
            )

    def save(self, fact: Fact, source="chat", document_id=None, demo=False, edit=None, db=None):
        if db is None:
            with self.connect(True) as conn:
                return self.save(fact, source, document_id, demo, edit, conn)
        text = clean(fact.content)
        if not text:
            raise ValueError("Ký ức trống")
        topic = (
            fold(clean(fact.topic))
            if fact.memory_type in ("decision", "preference", "goal")
            else ""
        )
        at = stamp(fact.occurred_at)
        vector = embed(text, self.encoder).tobytes()
        if edit is not None:
            old = db.execute("SELECT * FROM memories WHERE id=?", (edit,)).fetchone()
            if not old:
                raise KeyError(edit)
            demo = old["demo"]
            db.execute(
                "UPDATE memories SET content=?,embedding=?,encoder=? WHERE id=?",
                (text, vector, self.encoder, edit),
            )
            for table in ("mentions", "relations"):
                db.execute(f"DELETE FROM {table} WHERE memory_id=?", (edit,))
            db.execute("DELETE FROM search WHERE rowid=?", (edit,))
            mid = edit
        else:
            match = db.execute(
                """SELECT id FROM memories WHERE content=? AND demo=? AND document_id IS ?
             AND substr(occurred_at,1,10)=? AND topic=?""",
                (text, demo, document_id, at[:10], topic),
            ).fetchone()
            if match:
                db.execute(
                    "UPDATE memories SET retention_score=min(3,retention_score+.1),importance=max(importance,?) WHERE id=?",
                    (fact.importance, match["id"]),
                )
                return public(
                    db.execute("SELECT * FROM memories WHERE id=?", tuple(match)).fetchone()
                )
            mid = db.execute(
                """INSERT INTO memories(content,memory_type,source,document_id,occurred_at,ingested_at,
            valid_from,topic,importance,embedding,encoder,demo) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    text,
                    fact.memory_type,
                    source,
                    document_id,
                    at,
                    stamp(),
                    at,
                    topic,
                    fact.importance,
                    vector,
                    self.encoder,
                    demo,
                ),
            ).lastrowid
            self.relink(db, topic, demo)
        db.execute("INSERT INTO search(rowid,content) VALUES(?,?)", (mid, fold(text)))
        names = {}

        def entity(name, kind="topic"):
            name = clean(name)[:100]
            key = name.casefold()
            if key not in names:
                db.execute(
                    "INSERT OR IGNORE INTO entities(name,kind,key) VALUES(?,?,?)", (name, kind, key)
                )
                eid = db.execute("SELECT id FROM entities WHERE key=?", (key,)).fetchone()[0]
                db.execute("INSERT OR IGNORE INTO mentions VALUES(?,?)", (mid, eid))
                names[key] = eid
            return names[key]

        for e in fact.entities:
            entity(e.name, e.kind)
        for link in fact.relations:
            a, b = entity(link.source), entity(link.target)
            if a != b:
                db.execute(
                    "INSERT OR IGNORE INTO relations VALUES(?,?,?,?)",
                    (mid, a, b, clean(link.relation)),
                )
        if not fact.relations and names:
            ids = list(names.values())
            for other in ids[1:]:
                db.execute(
                    "INSERT OR IGNORE INTO relations VALUES(?,?,?,?)",
                    (
                        mid,
                        ids[0],
                        other,
                        {"decision": "DECIDED", "preference": "PREFERS", "goal": "GOAL"}.get(
                            fact.memory_type, "RELATED"
                        ),
                    ),
                )
        if edit is not None:
            self.prune(db)
        return public(db.execute("SELECT * FROM memories WHERE id=?", (mid,)).fetchone())

    def prune(self, db):
        db.execute("DELETE FROM entities WHERE id NOT IN (SELECT entity_id FROM mentions)")

    def delete(self, mid):
        with self.connect(True) as db:
            r = db.execute(
                "DELETE FROM memories WHERE id=? RETURNING topic,demo", (mid,)
            ).fetchone()
            if not r:
                raise KeyError(mid)
            self.relink(db, *r)
            self.prune(db)

    def timeline(self):
        return self.rows("SELECT * FROM memories ORDER BY occurred_at DESC,id DESC")

    def documents(self):
        return self.rows("""SELECT d.*,count(m.id) AS count FROM documents d LEFT JOIN memories m
        ON m.document_id=d.id GROUP BY d.id ORDER BY d.id DESC""")
