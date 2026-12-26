import asyncio
import hashlib
from pathlib import Path
from uuid import uuid4

from app.db.models import stamp
from app.ingestion.parsers import chunks, parse
from app.ingestion.web import article
from app.memory.extractor import extract
from app.memory.pii_guard import clean


def insert_document(store, db, title, kind, data, text, facts, demo=False, keep=False):
    digest = hashlib.sha256(data).hexdigest()
    old = db.execute("SELECT id FROM documents WHERE hash=? AND demo=?", (digest, demo)).fetchone()
    if old:
        return dict(id=old[0], count=0, duplicate=True)
    path = uuid4().hex + "." + kind if keep and "[đã che]" not in text else None
    doc = db.execute(
        "INSERT INTO documents(title,source_type,raw_path,summary,created_at,demo,hash) VALUES(?,?,?,?,?,?,?)",
        (clean(title), kind, path, text[:250], stamp(), demo, digest),
    ).lastrowid
    ids = {store.save(f, kind, doc, demo, db=db)["id"] for f in facts}
    if path:
        (store.vault / path).write_bytes(data)
    return dict(id=doc, count=len(ids), redacted="[đã che]" in text)


async def ingest(store, client, name=None, data=None, url=None):
    if url:
        name, text = await asyncio.to_thread(article, url)
        kind, at, data = "url", None, text.encode()
    else:
        name = Path(name).name
        kind = Path(name).suffix[1:].lower()
        text, at = await asyncio.to_thread(parse, name, data)
    digest = hashlib.sha256(data).hexdigest()
    existing = store.rows("SELECT id FROM documents WHERE hash=? AND demo=0", (digest,))
    if existing:
        return dict(id=existing[0]["id"], count=0, duplicate=True)
    facts = []
    for piece in chunks(text):
        facts.extend(await extract(client, piece, at, document=True))

    def commit():
        with store.connect(True) as db:
            return insert_document(
                store,
                db,
                name,
                kind,
                data,
                text,
                facts,
                keep=client.cfg.store_originals and not url,
            )

    return await asyncio.to_thread(commit)
