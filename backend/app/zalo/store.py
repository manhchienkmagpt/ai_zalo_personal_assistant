import calendar
import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import Lock

from app.db.models import now, stamp

from .privacy import protect, seal, unseal, words

SCHEMA = """
CREATE TABLE IF NOT EXISTS vault (key BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS bridge (id INTEGER PRIMARY KEY, challenge TEXT, expires TEXT, credential TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS people (person TEXT PRIMARY KEY, identity BLOB);
CREATE TABLE IF NOT EXISTS evidence (
 id TEXT PRIMARY KEY, room TEXT, person TEXT, sent TEXT NOT NULL,
 revision TEXT NOT NULL, fingerprint TEXT, payload BLOB, has_file INTEGER);
CREATE INDEX IF NOT EXISTS by_time ON evidence(sent);
CREATE INDEX IF NOT EXISTS by_person ON evidence(person);
CREATE TABLE IF NOT EXISTS terms (
 term TEXT, source TEXT REFERENCES evidence(id) ON DELETE CASCADE,
 PRIMARY KEY(term,source)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS by_source ON terms(source);
CREATE TABLE IF NOT EXISTS inputs (id TEXT PRIMARY KEY, signature TEXT, watermark TEXT, seen TEXT, retry INTEGER);
CREATE TABLE IF NOT EXISTS threads (id TEXT PRIMARY KEY, owner TEXT, created TEXT, title BLOB);
CREATE TABLE IF NOT EXISTS turns (
 id INTEGER PRIMARY KEY AUTOINCREMENT, thread TEXT REFERENCES threads(id) ON DELETE CASCADE,
 created TEXT, body BLOB);
CREATE INDEX IF NOT EXISTS by_thread ON turns(thread,id);
CREATE TABLE IF NOT EXISTS refs (
 turn INTEGER REFERENCES turns(id) ON DELETE CASCADE, source TEXT,
 PRIMARY KEY(turn,source)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS by_ref ON refs(source);
CREATE TABLE IF NOT EXISTS kg_nodes (
 id TEXT PRIMARY KEY, kind TEXT NOT NULL, label BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS kg_edges (
 src TEXT NOT NULL REFERENCES kg_nodes(id) ON DELETE CASCADE,
 dst TEXT NOT NULL REFERENCES kg_nodes(id) ON DELETE CASCADE,
 relation TEXT NOT NULL,
 source TEXT NOT NULL REFERENCES evidence(id) ON DELETE CASCADE,
 sent TEXT NOT NULL,
 PRIMARY KEY(src,dst,relation,source)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS by_kg_source ON kg_edges(source);
CREATE INDEX IF NOT EXISTS by_kg_sent ON kg_edges(sent);
"""


def cutoff(dt):
    n = dt.year * 12 + dt.month - 4
    y, m = divmod(n, 12)
    return stamp(dt.replace(year=y, month=m + 1, day=min(dt.day, calendar.monthrange(y, m + 1)[1])))


def invalidate(db, source):
    db.execute(
        "UPDATE turns SET body=NULL WHERE id IN (SELECT turn FROM refs WHERE source=?)", (source,)
    )
    db.execute("DELETE FROM refs WHERE turn IN (SELECT id FROM turns WHERE body IS NULL)")
    db.execute("DELETE FROM terms WHERE source=?", (source,))
    db.execute("DELETE FROM kg_edges WHERE source=?", (source,))
    db.execute(
        "DELETE FROM kg_nodes WHERE NOT EXISTS(SELECT 1 FROM kg_edges WHERE src=kg_nodes.id OR dst=kg_nodes.id)"
    )


def trim(db, dt):
    edge = cutoff(dt)
    db.execute("DELETE FROM turns WHERE created<=?", (edge,))
    db.execute(
        "DELETE FROM threads WHERE created<=? AND NOT EXISTS(SELECT 1 FROM turns WHERE thread=threads.id)",
        (edge,),
    )
    db.execute(
        """UPDATE turns SET body=NULL WHERE id IN
        (SELECT r.turn FROM refs r JOIN evidence e ON r.source=e.id WHERE e.sent<=?)""",
        (edge,),
    )
    db.execute("DELETE FROM refs WHERE turn IN (SELECT id FROM turns WHERE body IS NULL)")
    db.execute("DELETE FROM evidence WHERE sent<=?", (edge,))
    db.execute(
        "DELETE FROM people WHERE NOT EXISTS(SELECT 1 FROM evidence WHERE person=people.person AND payload IS NOT NULL)"
    )
    db.execute(
        "DELETE FROM kg_nodes WHERE NOT EXISTS(SELECT 1 FROM kg_edges WHERE src=kg_nodes.id OR dst=kg_nodes.id)"
    )


class Vault:
    def __init__(self, cfg, clock=now):
        self.cfg, self.clock = cfg, clock
        root = Path(cfg.data_dir) / "zalo"
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "local.sqlite3"
        self.inbox = (
            Path(cfg.zalo_inbox).expanduser().resolve() if cfg.zalo_inbox else root / "inbox"
        )
        if not cfg.zalo_inbox:
            self.inbox.mkdir(exist_ok=True)
        self.sync_lock = Lock()
        self.owner_lock = Lock()
        self.browser = root / "browser.dpapi"
        self.report = {}
        self.epoch = 0
        with self.db() as db:
            db.executescript(SCHEMA)
            cols = {r[1] for r in db.execute("PRAGMA table_info(threads)").fetchall()}
            if "title" not in cols:
                db.execute("ALTER TABLE threads ADD COLUMN title BLOB")
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT key FROM vault").fetchone()
            if row:
                self.key = protect(row[0], True)
            else:
                self.key = os.urandom(32)
                db.execute("INSERT INTO vault VALUES(?)", (protect(self.key),))
            trim(db, self.clock())

    def owns_browser(self, owner):
        # First local browser is paired to this Windows account. A forged
        # session header must not be sufficient to query a different profile.
        with self.owner_lock:
            if not self.browser.exists():
                with self.browser.open("xb") as f:
                    f.write(protect(owner.encode()))
            return hmac.compare_digest(protect(self.browser.read_bytes(), True), owner.encode())

    @contextmanager
    def db(self, write=False):
        db = sqlite3.connect(self.path, timeout=12)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            db.execute("PRAGMA temp_store=MEMORY")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            if write:
                trim(db, self.clock())
            yield db
            db.commit()
            if write and db.total_changes:
                self.epoch += 1
        finally:
            db.close()

    def digest(self, *values):
        import json

        return hmac.new(
            self.key,
            json.dumps(values, ensure_ascii=False, sort_keys=True).encode(),
            hashlib.sha256,
        ).hexdigest()

    def index(self, db, key, text):
        db.executemany(
            "INSERT OR IGNORE INTO terms VALUES(?,?)",
            ((self.digest("word", w), key) for w in set(words(text))),
        )

    def create(self, owner):
        tid = secrets.token_hex(16)
        with self.db(True) as db:
            db.execute(
                "INSERT INTO threads(id,owner,created,title) VALUES(?,?,?,NULL)",
                (tid, owner, stamp(self.clock())),
            )
        return tid

    def verify(self, db, owner, tid):
        if not db.execute("SELECT 1 FROM threads WHERE id=? AND owner=?", (tid, owner)).fetchone():
            raise KeyError(tid)

    def rename(self, owner, tid, title: str):
        clean_title = " ".join((title or "").split())[:100]
        with self.db(True) as db:
            self.verify(db, owner, tid)
            db.execute(
                "UPDATE threads SET title=? WHERE id=? AND owner=?",
                (seal(clean_title) if clean_title else None, tid, owner),
            )
        return clean_title

    def delete_thread(self, owner, tid):
        with self.db(True) as db:
            self.verify(db, owner, tid)
            db.execute("DELETE FROM threads WHERE id=? AND owner=?", (tid, owner))

    def threads(self, owner):
        with self.db(True) as db:
            rows = db.execute(
                """SELECT t.id,t.title,m.body,coalesce(m.created,t.created) updated FROM threads t
            LEFT JOIN turns m ON m.id=(SELECT max(id) FROM turns WHERE thread=t.id)
            WHERE t.owner=? ORDER BY updated DESC""",
                (owner,),
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "title": (
                        unseal(r["title"])
                        if r["title"]
                        else (
                            unseal(r["body"])["question"][:70]
                            if r["body"]
                            else "Cuộc trò chuyện"
                        )
                    ),
                    "updated": r["updated"],
                }
                for r in rows
            ]

    def log(self, owner, tid):
        with self.db(True) as db:
            self.verify(db, owner, tid)
            rows = db.execute("SELECT * FROM turns WHERE thread=? ORDER BY id", (tid,)).fetchall()
            return [
                dict(
                    id=r["id"],
                    created=r["created"],
                    **(
                        unseal(r["body"])
                        if r["body"]
                        else {
                            "question": "",
                            "answer": "Nguồn đã thay đổi hoặc hết hạn. Cậu hỏi lại mình nhé.",
                            "sources": [],
                        }
                    ),
                )
                for r in rows
            ]

    def get_files_dir(self):
        with self.db() as db:
            row = db.execute("SELECT value FROM settings WHERE key='files_dir'").fetchone()
            if row is not None:
                return row[0] or ""
        return (
            str(Path(self.cfg.zalo_files_dir).expanduser().resolve())
            if self.cfg.zalo_files_dir
            else ""
        )

    def set_files_dir(self, raw_path: str):
        cleaned = (raw_path or "").strip()
        if not cleaned:
            with self.db(True) as db:
                db.execute("INSERT OR REPLACE INTO settings VALUES('files_dir','')")
            return ""
        p = Path(cleaned).expanduser()
        if not p.is_absolute():
            raise ValueError("Cần nhập đường dẫn tuyệt đối tới thư mục tài liệu Zalo.")
        if p.is_symlink() or p.is_junction():
            raise ValueError("Không hỗ trợ thư mục liên kết (symlink/junction).")
        resolved = p.resolve()
        if not resolved.is_dir() or len(resolved.parts) <= 1:
            raise ValueError("Thư mục không tồn tại hoặc là thư mục gốc của ổ đĩa.")
        low = str(resolved).lower()
        if resolved == self.inbox or "zalodata" in low or "zalopc" in low:
            raise ValueError("Không chọn thư mục dữ liệu nội bộ Zalo hoặc thư mục inbox.")
        with self.db(True) as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES('files_dir',?)", (str(resolved),))
        return str(resolved)

    def get_sync_seconds(self):
        with self.db() as db:
            row = db.execute("SELECT value FROM settings WHERE key='sync_seconds'").fetchone()
            if row is not None and row[0] != "":
                return int(row[0])
        return int(self.cfg.zalo_sync_seconds)

    def set_sync_seconds(self, seconds: int):
        if seconds != 0 and seconds < 60:
            raise ValueError("Chu kỳ quét phải là 0 (thủ công) hoặc tối thiểu 60 giây.")
        if seconds > 86400 * 7:
            raise ValueError("Chu kỳ quét quá lớn.")
        with self.db(True) as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES('sync_seconds',?)", (str(seconds),))
        return seconds

    @staticmethod
    def suggested_files_dir():
        candidate = Path.home() / "Documents" / "Zalo Received Files"
        try:
            if candidate.is_dir() and not candidate.is_symlink() and not candidate.is_junction():
                return str(candidate.resolve())
        except OSError:
            pass
        return ""

    def status(self):
        with self.db(True) as db:
            n, files, latest = db.execute(
                "SELECT count(*),coalesce(sum(has_file),0),max(sent) FROM evidence WHERE payload IS NOT NULL"
            ).fetchone()
            kg_nodes = db.execute("SELECT count(*) FROM kg_nodes").fetchone()[0]
            kg_edges = db.execute("SELECT count(*) FROM kg_edges").fetchone()[0]
            seen, watermark = db.execute("SELECT max(seen),max(watermark) FROM inputs").fetchone()
            paired = bool(
                db.execute("SELECT 1 FROM bridge WHERE credential IS NOT NULL").fetchone()
            )
            web = db.execute("SELECT seen FROM inputs WHERE id='web'").fetchone()
            row = db.execute("SELECT value FROM settings WHERE key='files_dir'").fetchone()
            sync_row = db.execute("SELECT value FROM settings WHERE key='sync_seconds'").fetchone()
            interval = (
                int(sync_row[0])
                if sync_row is not None and sync_row[0] != ""
                else int(self.cfg.zalo_sync_seconds)
            )
            files_dir = (
                (row[0] or "")
                if row is not None
                else (
                    str(Path(self.cfg.zalo_files_dir).expanduser().resolve())
                    if self.cfg.zalo_files_dir
                    else ""
                )
            )
        return {
            "paired": paired,
            "web_seen": web[0] if web else None,
            "count": n,
            "files": files,
            "graph_nodes": kg_nodes,
            "graph_edges": kg_edges,
            "latest": latest,
            "seen": seen,
            "watermark": watermark,
            "report": self.report,
            "inbox": str(self.inbox),
            "files_dir": files_dir,
            "suggested_files_dir": self.suggested_files_dir(),
            "interval": interval,
            "epoch": self.epoch,
            "ai": self.cfg.zalo_ai and self.cfg.agy_enabled,
        }
