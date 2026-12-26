"""Read only explicit, portable exports. Never open Zalo's private application DB."""

import csv
import io
import json
import os
from collections import Counter
from datetime import datetime
from pathlib import Path

from app.db.models import ZONE, stamp
from app.ingestion.parsers import AUDIO, IMAGES, MAX, TEXT, parse

from . import graph
from .privacy import seal, strip_secrets
from .store import cutoff, invalidate, trim

FORMATS = {".json", ".jsonl", ".csv"}
LIMIT = 64 * 1024 * 1024


def instant(value):
    if value is None or value == "":
        return None
    try:
        if str(value).isdigit() or isinstance(value, (float, int)):
            ts = float(value)
            if ts > 1e11:
                ts /= 1000
            return stamp(datetime.fromtimestamp(ts, tz=ZONE))
        return stamp(str(value).strip())
    except OSError, TypeError, ValueError, OverflowError:
        return None


def decode(raw, ext):
    if not raw or len(raw) > LIMIT or ext not in FORMATS:
        raise ValueError
    s = raw.decode("utf-8-sig")
    if ext == ".jsonl":
        return {}, [json.loads(line) for line in s.splitlines() if line.strip()]
    if ext == ".csv":
        return {}, list(
            csv.DictReader(io.StringIO(s), delimiter=";" if ";" in s.splitlines()[0] else ",")
        )
    obj = json.loads(s)
    if isinstance(obj, list):
        return {}, obj
    if not isinstance(obj, dict):
        raise ValueError("Bản xuất không hợp lệ.")  # noqa: TRY004
    rows = obj.get("messages", obj.get("data"))
    if not isinstance(rows, list):
        raise ValueError("Thiếu danh sách tin nhắn.")  # noqa: TRY004
    return obj, rows


def safe_file(root, name):
    if not root or not name or ":" in name or Path(name).anchor or ".." in Path(name).parts:
        return None
    try:
        p = (root / name).resolve(strict=True)
        if (
            not p.is_relative_to(root.resolve())
            or not p.is_file()
            or p.suffix.lower() not in TEXT | IMAGES | AUDIO
        ):
            return None
        stat = p.stat()
        if stat.st_size > MAX or stat.st_nlink > 1:
            return None
        return p
    except OSError, ValueError:
        return None


def attachment(path):
    if path.suffix.lower() in AUDIO:
        from app.voice.stt import transcribe

        return transcribe(path.read_bytes(), offline=True)
    return parse(path.name, path.read_bytes())[0]


def describe(item, meta):
    room = str(
        item.get("conversation_id") or item.get("thread_id") or meta.get("conversation_id") or ""
    ).strip()
    mid = str(item.get("id") or item.get("message_id") or "").strip()
    text = item.get("text") or item.get("content") or item.get("message") or ""
    if isinstance(text, list):
        text = "".join(str(s.get("text", "") if isinstance(s, dict) else s) for s in text)
    if not room or not mid or not isinstance(text, str):
        raise ValueError
    return room, mid, text


def upsert(store, db, item, meta, folder, dt, stats, people):
    room, mid, text = describe(item, meta)
    key = store.digest("message", room, mid)
    prev = db.execute("SELECT * FROM evidence WHERE id=?", (key,)).fetchone()
    recalled = (
        str(item.get("recalled", "")).lower() in ("true", "1") or item.get("status") == "recalled"
    )
    sent = instant(item.get("sent_at") or item.get("timestamp") or item.get("date"))
    if recalled and prev:
        sent = prev["sent"]
    if not sent:
        stats["undated"] += 1
        return
    if not cutoff(dt) < sent <= stamp(dt):
        stats["outside"] += 1
        return
    updated = item.get("updated_at") or item.get("edited_at")
    rev = instant(updated) if updated else sent
    if not rev or rev < sent or rev > stamp(dt):
        raise ValueError
    if prev and (
        (not prev["payload"] and (prev["fingerprint"] != "conflict" or rev <= prev["revision"]))
        or (rev < prev["revision"] and (not recalled or updated))
    ):
        stats["unchanged"] += 1
        return
    group = store.digest("room", room)
    if recalled:
        invalidate(db, key)
        db.execute(
            "INSERT OR REPLACE INTO evidence VALUES(?,?,NULL,?,?,NULL,NULL,0)",
            (key, group, sent, rev),
        )
        stats["recalled"] += 1
        return
    if prev and prev["sent"] != sent:
        raise ValueError
    author = str(item.get("sender") or item.get("from") or "").strip()
    uid = item.get("sender_id") or item.get("from_id")
    person = store.digest("person", str(uid)) if uid else store.digest("unknown", key)
    room_name = str(item.get("conversation") or item.get("group") or meta.get("conversation") or "")
    paths = item.get("attachments") or ([item["file"]] if item.get("file") else [])
    if not isinstance(paths, list) or len(paths) > 30:
        raise ValueError
    files = []
    for entry in paths:
        name = entry.get("path") if isinstance(entry, dict) else entry
        if not isinstance(name, str):
            raise TypeError
        path = safe_file(folder, name)
        if path:
            st = path.stat()
            files.append((path, st.st_mtime_ns, st.st_size))
        else:
            stats["missing"] += 1
    if not text.strip() and not files and not prev:
        stats["skipped"] += 1
        return
    content = store.digest(author, room_name, person, text, paths)
    version = content + ":" + store.digest([(t, n) for _, t, n in files])
    if (
        prev
        and prev["fingerprint"] == version
        and (prev["revision"] == rev or meta.get("_observed_web"))
        and prev["has_file"] == len(files)
    ):
        stats["unchanged"] += 1
        return
    if prev and rev == prev["revision"] and prev["fingerprint"].partition(":")[0] != content:
        # Two incompatible versions without a reliable order are not safe to use.
        stats["conflict"] += 1
        invalidate(db, key)
        db.execute(
            "UPDATE evidence SET payload=NULL, person=NULL, fingerprint='conflict', has_file=0 WHERE id=?",
            (key,),
        )
        return
    docs = []
    for path, _, _ in files:
        try:
            docs.append([strip_secrets(path.name), strip_secrets(attachment(path))])
        except Exception:  # noqa: BLE001 - isolate per-file parser failures without leaking a path
            stats["failed_files"] += 1
    if prev:
        invalidate(db, key)
    body = {
        "watermark": instant(meta.get("exported_at")),
        "group": strip_secrets(room_name),
        "text": strip_secrets(text),
        "docs": docs,
        "known": bool(uid),
    }
    if person not in people:
        db.execute(
            "INSERT OR REPLACE INTO people VALUES(?,?)", (person, seal(strip_secrets(author)))
        )
        people.add(person)
    db.execute(
        "INSERT OR REPLACE INTO evidence VALUES(?,?,?,?,?,?,?,?)",
        (key, group, person, sent, rev, version, seal(body), len(docs)),
    )
    store.index(
        db, key, " ".join([author, room_name, body["text"], *(s for doc in docs for s in doc)])
    )
    graph.index_evidence(store, db, key, sent, room_name, author, person, body["text"], docs)
    stats["updated" if prev else "added"] += 1


def ingest(store, raw, ext, source="upload", signature="", folder=None):
    meta, rows = decode(raw, ext)
    meta["_observed_web"] = source == "web"
    if not rows:
        raise ValueError
    stats = Counter()
    dt = store.clock()
    watermark = instant(meta.get("exported_at"))
    if watermark and watermark > stamp(dt):
        raise ValueError
    with store.db(True) as db:
        people = set()
        for item in rows:
            try:
                if not isinstance(item, dict):
                    raise TypeError
                upsert(store, db, item, meta, folder, dt, stats, people)
            except ValueError, TypeError, OverflowError:
                stats["invalid"] += 1
        if stats["invalid"] == len(rows):
            raise ValueError
        trim(db, dt)
        retry = bool(stats["missing"] or stats["failed_files"] or stats["invalid"])
        db.execute(
            "INSERT OR REPLACE INTO inputs VALUES(?,?,?,?,?)",
            (source, signature, watermark, stamp(dt), retry),
        )
    return stats


def upload(store, raw, ext):
    with store.sync_lock:
        stats = ingest(store, raw, ext)
        store.report = dict(stats)
    return dict(stats)


def file_signature(store, root):
    # Zip, image and document bodies stay untouched on an idle scan.
    entries = []
    if root and root.is_dir():
        for folder, dirs, names in os.walk(root, followlinks=False):
            directory = Path(folder)
            dirs[:] = [
                name
                for name in dirs
                if not (directory / name).is_symlink() and not (directory / name).is_junction()
            ]
            for name in names:
                path = directory / name
                if path.suffix.lower() not in TEXT | IMAGES | AUDIO or path.is_symlink():
                    continue
                st = path.stat()
                entries.append((str(path.relative_to(root)), st.st_size, st.st_mtime_ns))
    return store.digest(sorted(entries))


def sync_files_dir(store, known, total):
    folder_str = store.get_files_dir()
    if not folder_str:
        return
    base = Path(folder_str)
    if not base.is_dir() or base.is_symlink() or base.is_junction():
        total["unavailable"] += 1
        return
    dt = store.clock()
    edge = cutoff(dt)
    now_stamp = stamp(dt)
    for root, dirs, files in os.walk(base, followlinks=False):
        folder = Path(root)
        dirs[:] = [
            d
            for d in dirs
            if not d.startswith(".")
            and not (folder / d).is_symlink()
            and not (folder / d).is_junction()
        ]
        for filename in sorted(files):
            if filename.startswith(("~$", ".")):
                continue
            p = folder / filename
            if p.suffix.lower() not in TEXT | IMAGES | AUDIO or p.is_symlink():
                continue
            try:
                st = p.stat()
                if st.st_size == 0 or st.st_size > MAX or st.st_nlink > 1:
                    continue
                sent = stamp(datetime.fromtimestamp(st.st_mtime, tz=ZONE))
                if not edge < sent <= now_stamp:
                    total["outside"] += 1
                    continue
                rel = str(p.relative_to(base)).replace("\\", "/")
                source = store.digest("received", rel)
                signature = f"{st.st_size}:{st.st_mtime_ns}"
                if known.get(source) == signature:
                    total["skipped_inputs"] += 1
                    continue
                extracted = attachment(p)
                if p.stat().st_mtime_ns != st.st_mtime_ns:
                    continue
                group_suffix = p.parent.name if p.parent != base else ""
                group_name = (
                    f"Tài liệu Zalo · {group_suffix}" if group_suffix else "Tài liệu Zalo"
                )
                key = store.digest("message", "received", rel)
                room = store.digest("room", "received:" + group_name)
                person = store.digest("person", "received:zalo-files")
                doc_name = strip_secrets(p.name)
                doc_body = strip_secrets(extracted or "")
                version = store.digest("received", rel, signature)
                with store.db(True) as db:
                    prev = db.execute("SELECT * FROM evidence WHERE id=?", (key,)).fetchone()
                    if prev:
                        invalidate(db, key)
                    body = {
                        "watermark": now_stamp,
                        "group": strip_secrets(group_name),
                        "text": doc_name,
                        "docs": [[doc_name, doc_body]],
                        "known": False,
                    }
                    db.execute(
                        "INSERT OR REPLACE INTO people VALUES(?,?)",
                        (person, seal("Tài liệu Zalo")),
                    )
                    db.execute(
                        "INSERT OR REPLACE INTO evidence VALUES(?,?,?,?,?,?,?,?)",
                        (key, room, person, sent, now_stamp, version, seal(body), 1),
                    )
                    store.index(db, key, " ".join([group_name, doc_name, doc_body]))
                    graph.index_evidence(
                        store, db, key, sent, group_name, "", person, doc_name, [[doc_name, doc_body]]
                    )
                    trim(db, dt)
                    db.execute(
                        "INSERT OR REPLACE INTO inputs VALUES(?,?,?,?,0)",
                        (source, signature, now_stamp, now_stamp),
                    )
                total["updated" if prev else "added"] += 1
            except Exception:  # noqa: BLE001
                total["failed_files"] += 1


def sync(store):
    if not store.sync_lock.acquire(blocking=False):
        return {"busy": 1}
    total = Counter()
    try:
        with store.db(True) as db:
            known = {
                r["id"]: r["signature"] for r in db.execute("SELECT * FROM inputs WHERE retry=0")
            }
        if not store.inbox.is_dir():
            total["unavailable"] = 1
        for root, dirs, files in os.walk(store.inbox, followlinks=False):
            folder = Path(root)
            dirs[:] = [
                d
                for d in dirs
                if d.lower() != "attachments"
                and not (folder / d).is_symlink()
                and not (folder / d).is_junction()
            ]
            files_root = folder / "attachments"
            if files_root.is_symlink() or files_root.is_junction():
                files_root = None
            attachments = None
            for filename in sorted(files):
                p = folder / filename
                if p.suffix.lower() not in FORMATS or p.is_symlink():
                    continue
                try:
                    source = store.digest("input", str(p))
                    st = p.stat()
                    if st.st_size > LIMIT or st.st_nlink > 1:
                        raise ValueError
                    if attachments is None:
                        attachments = file_signature(store, files_root)
                    signature = f"{st.st_size}:{st.st_mtime_ns}:{attachments}"
                    if known.get(source) == signature:
                        total["skipped_inputs"] += 1
                        continue
                    raw = p.read_bytes()
                    if p.stat().st_mtime_ns != st.st_mtime_ns:
                        raise ValueError
                    total.update(
                        ingest(store, raw, p.suffix.lower(), source, signature, files_root)
                    )
                except ValueError, OSError, RecursionError, csv.Error:
                    total["failed_inputs"] += 1
        sync_files_dir(store, known, total)
        store.report = dict(total)
        return store.report
    finally:
        store.sync_lock.release()
