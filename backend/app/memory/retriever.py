import re
from datetime import datetime, timedelta
from math import exp

import numpy as np

from app.db.database import public
from app.db.models import now, stamp
from app.memory.embeddings import embed, fold, words
from app.memory.graph_store import proximity, snapshot


def interval(query):
    text = fold(query)
    today = now().date()
    if "hom qua" in text:
        return today - timedelta(days=1), today
    if "tuan qua" in text:
        return today - timedelta(days=6), today + timedelta(days=1)
    if "thang truoc" in text:
        end = today.replace(day=1)
        return (end - timedelta(days=1)).replace(day=1), end
    if m := re.search(r"\bthang (1[012]|0?[1-9])\b(?:[/ ](?:nam )?(\d{4}))?", text):
        month = int(m[1])
        start = today.replace(
            year=int(m[2] or today.year - (month > today.month)), month=month, day=1
        )
        return start, (start + timedelta(days=32)).replace(day=1)
    return None


def retrieve(store, query, as_of=None, k=6, history=False, reinforce=True):
    at = stamp(as_of, end=True)
    span = interval(query)
    historical = (
        history
        or span
        or re.search("truoc day|da tung|lich su|sau do|vi sao.*doi|thay doi|ban dau", fold(query))
    )
    terms = list(
        dict.fromkeys(
            t
            for t in words(query)
            if t
            not in [
                "minh",
                "toi",
                "cua",
                "la",
                "gi",
                "da",
                "nao",
                "ban",
                "co",
                "the",
                "cho",
                "ve",
                "nho",
                "va",
                "o",
                "voi",
                "hoi",
                "hay",
                "mot",
                "thi",
                "sao",
                "dung",
                "tung",
                "truoc",
                "day",
                "do",
            ]
        )
    )[:40]
    sql = "SELECT * FROM memories WHERE valid_from<=?"
    args = [at]
    if span:
        sql += " AND occurred_at>=? AND occurred_at<?"
        args.extend(map(stamp, span))
    if not historical:
        sql += " AND (valid_until IS NULL OR valid_until>?)"
        args.append(at)
    with store.connect() as db:
        rows = db.execute(sql, args).fetchall()
        if not historical:
            # A demo preference must never override the owner's current choice.
            personal = {r["topic"] for r in rows if not r["demo"] and r["topic"]}
            rows = [r for r in rows if not r["demo"] or r["topic"] not in personal]
        if not rows:
            return []
        matches = (
            {
                r[0]: -r[1]
                for r in db.execute(
                    "SELECT rowid,bm25(search) FROM search WHERE search MATCH ?",
                    (" OR ".join(f'"{t}"' for t in terms),),
                )
            }
            if terms
            else {}
        )
    graph = proximity(snapshot(store, as_of), query)
    vec = embed(query if store.encoder else " ".join(terms), store.encoder)
    sims = np.stack([np.frombuffer(r["embedding"], dtype=np.float32) for r in rows]) @ vec
    best = max([matches.get(r["id"], 0) for r in rows] + [1e-9])
    scores = {}
    for r, v in zip(rows, sims):
        i = r["id"]
        lexical = matches.get(i, 0) / best
        age = (datetime.fromisoformat(at) - datetime.fromisoformat(r["occurred_at"])).days
        temporal = 0.5 * r["importance"] + 0.5 * exp(-age / (45 * r["retention_score"]))
        if lexical or graph.get(i) or v > (0.35 if store.encoder else 0.19) or span:
            scores[i] = 0.40 * float(v) + 0.25 * lexical + 0.20 * graph.get(i, 0) + 0.15 * temporal
    if historical:
        for r in rows:
            i, n = r["id"], r["superseded_by_id"]
            if n and (n in scores or i in scores):
                score = 0.94 * max(scores.get(n, 0), scores.get(i, 0))
                for idx in (n, i):
                    scores[idx] = max(scores.get(idx, 0), score)
    top = sorted(
        (r for r in rows if r["id"] in scores), key=lambda r: scores[r["id"]], reverse=True
    )[:k]
    if top and reinforce:
        with store.connect(True) as db:
            db.executemany(
                "UPDATE memories SET retention_score=min(3,retention_score+.05),access_count=access_count+1 WHERE id=?",
                [(r["id"],) for r in top],
            )
    return [dict(public(r), score=scores[r["id"]]) for r in top]
