"""DPAPI-encrypted 3-month Knowledge Graph for the local Zalo vault."""

import re
from collections import defaultdict
from datetime import datetime, timedelta

import networkx as nx

from app.db.models import ZONE, stamp

from .privacy import PATTERNS, URL, fold, redact, seal, strip_secrets, unseal, words

# Patterns to extract clean academic/work topics and deadlines from Vietnamese Zalo text.
TOPIC_PHRASES = re.compile(
    r"(?i)\b("
    r"(?:đồ án|dự án|bài tập|báo cáo|đề cương|tiểu luận|luận văn|nghiên cứu khoa học|"
    r"môn học|môn|lớp|thuyết trình|thực hành|lịch thi|kỳ thi|học phí|kế hoạch|hội thảo|"
    r"bài kiểm tra|slide|mã nguồn|cơ sở dữ liệu|hệ thống|ứng dụng)"
    r"(?:\s+[^\W\d_][\w-]*){0,3}"
    r")"
)
ACRONYM = re.compile(r"\b(?:KMA|ATBM|NCKH|AI|ML|NLP|API|SQL|DBMS|OS|OOP|UI|UX|CNTT|ATTT|CNPM)\b")
DEADLINE_RE = re.compile(
    r"(?i)\b("
    r"(?:trước\s+)?(?:[01]?\d|2[0-3])(?:[:h][0-5]\d|h|\s+giờ)(?:\s+(?:thứ\s+(?:hai|ba|tư|năm|sáu|bảy|[2-7])|chủ\s+nhật|hôm\s+nay|ngày\s+mai|tuần\s+(?:này|sau|tới)|ngày\s+\d{1,2}(?:/\d{1,2})?))?"
    r"|(?:hạn\s+nộp|deadline|nộp\s+trước)\s+(?:ngày\s+)?\d{1,2}(?:/\d{1,2}(?:/\d{2,4})?)?"
    r"|(?:ngày\s+\d{1,2}/\d{1,2}(?:/\d{2,4})?)"
    r"|(?:thứ\s+(?:hai|ba|tư|năm|sáu|bảy)|chủ\s+nhật)(?:\s+(?:tuần\s+(?:này|sau|tới)))?"
    r")\b"
)
TRAILING_STOP = {
    "la",
    "cua",
    "va",
    "hay",
    "hoac",
    "nhe",
    "nha",
    "roi",
    "chua",
    "khong",
    "duoc",
    "trong",
    "vao",
    "tu",
    "den",
    "truoc",
    "sau",
    "cho",
    "voi",
    "thi",
    "ma",
    "de",
    "can",
    "phai",
    "se",
    "da",
    "dang",
    "rat",
    "qua",
    "nay",
    "do",
    "kia",
    "nay",
    "khi",
    "nao",
    "gi",
    "dau",
    "ai",
}


def sanitize_label(value: str, limit: int = 80) -> str:
    text = URL.sub("", strip_secrets(value or ""))
    for pat in PATTERNS.values():
        text = pat.sub("", text)
    text = re.sub(r"\s+", " ", text).strip(" .,;:-–—[]()\"'")
    return text[:limit].strip()


def clean_topic(raw: str) -> str:
    toks = raw.strip().split()
    while len(toks) > 1 and fold(toks[-1]) in TRAILING_STOP:
        toks.pop()
    label = sanitize_label(" ".join(toks), 48)
    if len(label) < 3 or fold(label) in TRAILING_STOP:
        return ""
    if "[" in label or "]" in label:
        return ""
    return label


def extract_topics(text: str) -> list[str]:
    found = {}
    for m in TOPIC_PHRASES.finditer(text or ""):
        label = clean_topic(m.group(1))
        if label:
            key = " ".join(words(label))
            if key and len(key) >= 3:
                found.setdefault(key, label)
    for m in ACRONYM.finditer(text or ""):
        label = m.group(0)
        found.setdefault(label.lower(), label)
    return list(found.values())[:6]


def extract_deadlines(text: str, sent_iso: str) -> list[str]:
    found = {}
    base_date = None
    try:
        base_date = datetime.fromisoformat(sent_iso).astimezone(ZONE).date()
    except ValueError:
        pass
    for m in DEADLINE_RE.finditer(text or ""):
        raw = sanitize_label(m.group(0), 42)
        if not raw or "[" in raw:
            continue
        low = fold(raw)
        if base_date and "ngay mai" in low:
            raw = f"{raw} ({(base_date + timedelta(days=1)).strftime('%d/%m')})"
        elif base_date and "hom nay" in low:
            raw = f"{raw} ({base_date.strftime('%d/%m')})"
        key = " ".join(words(raw))
        if key:
            found.setdefault(key, raw)
    return list(found.values())[:4]


def index_evidence(
    store,
    db,
    evidence_id: str,
    sent: str,
    group_name: str,
    author: str,
    person_id: str,
    text: str,
    docs: list[list[str]],
):
    """Extract entities & relations for one active evidence row and persist DPAPI-encrypted."""
    db.execute("DELETE FROM kg_edges WHERE source=?", (evidence_id,))
    nodes: dict[str, tuple[str, str]] = {}
    edges: set[tuple[str, str, str]] = set()

    def add_node(kind: str, canonical: str, display: str) -> str | None:
        label = sanitize_label(display)
        norm = " ".join(words(canonical or label))
        if not label or not norm:
            return None
        nid = store.digest("kg", kind, norm)
        nodes[nid] = (kind, label)
        return nid

    group_id = add_node("group", group_name or "Tin nhắn Zalo", group_name or "Tin nhắn Zalo")
    person_label = author if author and author != "Tài liệu Zalo" else ""
    person_node = add_node("person", person_id, person_label) if person_label else None
    if person_node and group_id:
        edges.add((person_node, group_id, "SENT_IN"))

    file_nodes = []
    file_text_parts = []
    for doc_name, doc_body in docs or []:
        fid = add_node("file", doc_name, doc_name)
        if fid:
            file_nodes.append(fid)
            if person_node:
                edges.add((person_node, fid, "SHARED_FILE"))
            if group_id:
                edges.add((group_id, fid, "HAS_FILE"))
        if doc_body:
            file_text_parts.append(doc_body[:1500])

    # Also detect inline "[Tệp] filename" synced from Zalo Web file cards
    if text and text.startswith("[Tệp] "):
        inline_name = text[6:].strip()
        fid = add_node("file", inline_name, inline_name)
        if fid:
            file_nodes.append(fid)
            if person_node:
                edges.add((person_node, fid, "SHARED_FILE"))
            if group_id:
                edges.add((group_id, fid, "HAS_FILE"))

    combined = "\n".join(filter(None, [text, *file_text_parts]))
    topic_nodes = []
    for topic in extract_topics(combined):
        tid = add_node("topic", topic, topic)
        if tid:
            topic_nodes.append(tid)
            if person_node:
                edges.add((person_node, tid, "DISCUSSED"))
            if group_id:
                edges.add((group_id, tid, "ABOUT"))
            for fid in file_nodes:
                edges.add((fid, tid, "ABOUT"))

    for deadline in extract_deadlines(combined, sent):
        did = add_node("deadline", deadline, deadline)
        if did:
            if topic_nodes:
                for tid in topic_nodes[:2]:
                    edges.add((tid, did, "DEADLINE"))
            elif group_id:
                edges.add((group_id, did, "DEADLINE"))
            for fid in file_nodes[:2]:
                edges.add((fid, did, "DEADLINE"))

    for nid, (kind, label) in nodes.items():
        db.execute(
            "INSERT OR IGNORE INTO kg_nodes(id, kind, label) VALUES(?,?,?)",
            (nid, kind, seal(label)),
        )
    for src, dst, rel in edges:
        if src != dst:
            db.execute(
                "INSERT OR IGNORE INTO kg_edges(src, dst, relation, source, sent) VALUES(?,?,?,?,?)",
                (src, dst, rel, evidence_id, sent),
            )


def prune_orphans(db):
    db.execute(
        "DELETE FROM kg_nodes WHERE NOT EXISTS(SELECT 1 FROM kg_edges WHERE src=kg_nodes.id OR dst=kg_nodes.id)"
    )


def ensure_built(store, db):
    """Backfill graph for pre-existing active 3-month evidence rows if kg_edges is empty."""
    has_edges = db.execute("SELECT 1 FROM kg_edges LIMIT 1").fetchone()
    if has_edges:
        return
    rows = db.execute(
        "SELECT id, person, sent, payload FROM evidence WHERE payload IS NOT NULL"
    ).fetchall()
    if not rows:
        return
    people_map = {
        r["person"]: unseal(r["identity"]) for r in db.execute("SELECT person, identity FROM people")
    }
    for r in rows:
        data = unseal(r["payload"])
        index_evidence(
            store,
            db,
            r["id"],
            r["sent"],
            data.get("group", ""),
            people_map.get(r["person"], ""),
            r["person"] or "",
            data.get("text", ""),
            data.get("docs", []),
        )
    prune_orphans(db)


def proximity(store, db, question: str, start: str, end: str) -> dict[str, float]:
    """2-hop NetworkX + Personalized PageRank score over active Zalo KG."""
    ensure_built(store, db)
    edges = db.execute(
        "SELECT src, dst, source FROM kg_edges WHERE sent>=? AND sent<?",
        (start, end),
    ).fetchall()
    if not edges:
        return {}
    node_ids = {e["src"] for e in edges} | {e["dst"] for e in edges}
    q_fold = " " + " ".join(words(question)) + " "
    q_case = question.casefold()
    seeds = []
    node_sources: dict[str, set[str]] = defaultdict(set)
    network = nx.Graph()
    for e in edges:
        network.add_edge(e["src"], e["dst"])
        node_sources[e["src"]].add(e["source"])
        node_sources[e["dst"]].add(e["source"])

    placeholders = ",".join("?" for _ in node_ids)
    for row in db.execute(
        f"SELECT id, kind, label FROM kg_nodes WHERE id IN ({placeholders})",
        tuple(node_ids),
    ):
        label = unseal(row["label"])
        if not label:
            continue
        if row["kind"] == "person":
            if re.search(r"(?<!\w)" + re.escape(label.casefold()) + r"(?!\w)", q_case):
                seeds.append(row["id"])
        else:
            norm = " ".join(words(label))
            if len(norm) >= 2 and (" " + norm + " " in q_fold):
                seeds.append(row["id"])
    if not seeds:
        return {}

    dist = nx.multi_source_dijkstra_path_length(network, seeds, cutoff=2)
    sub = network.subgraph(dist)
    seed_vec = {n: 1.0 / len(seeds) if n in seeds else 0.0 for n in sub}
    rank = dict(seed_vec)
    for _ in range(10):
        rank = {
            n: 0.25 * seed_vec[n]
            + 0.75 * sum(rank[nb] / max(1, sub.degree(nb)) for nb in sub[n])
            for n in sub
        }
    scores: dict[str, float] = {}
    for nid, d in dist.items():
        val = min(1.0, 1.0 / (1.0 + d) + rank.get(nid, 0.0))
        for src_id in node_sources[nid]:
            scores[src_id] = max(scores.get(src_id, 0.0), val)
    return scores


def snapshot(store, as_of=None):
    """Return a DPAPI-decrypted, PII-redacted graph snapshot strictly within the 3-month window."""
    at = stamp(as_of, end=True) if as_of else stamp(store.clock())
    with store.db(True) as db:
        ensure_built(store, db)
        earliest, latest, total_evidence = db.execute(
            "SELECT min(sent), max(sent), count(*) FROM evidence WHERE payload IS NOT NULL"
        ).fetchone()
        raw_edges = db.execute(
            """SELECT e.src, e.dst, e.relation, e.source, e.sent, ev.payload
               FROM kg_edges e
               JOIN evidence ev ON ev.id = e.source
               WHERE e.sent <= ? AND ev.payload IS NOT NULL
               ORDER BY e.sent DESC""",
            (at,),
        ).fetchall()
        if not raw_edges:
            return {
                "nodes": [],
                "edges": [],
                "earliest": earliest,
                "latest": latest,
                "stats": {"nodes": 0, "edges": 0, "evidence": total_evidence or 0},
            }

        node_ids = {r["src"] for r in raw_edges} | {r["dst"] for r in raw_edges}
        placeholders = ",".join("?" for _ in node_ids)
        node_meta = {}
        for r in db.execute(
            f"SELECT id, kind, label FROM kg_nodes WHERE id IN ({placeholders})",
            tuple(node_ids),
        ):
            node_meta[r["id"]] = (r["kind"], unseal(r["label"]))

        evidence_cache = {}
        node_evidence: dict[str, list[str]] = defaultdict(list)
        edge_agg: dict[tuple[str, str, str], dict] = {}

        for r in raw_edges:
            sid = r["source"]
            if sid not in evidence_cache:
                data = unseal(r["payload"])
                first_file = data["docs"][0][0] if data.get("docs") else ""
                excerpt = data.get("text") or (data["docs"][0][1][:240] if data.get("docs") else "")
                evidence_cache[sid] = {
                    "id": sid[:12],
                    "group": redact(data.get("group", "")) or "Tin nhắn Zalo",
                    "sent": r["sent"],
                    "file": redact(first_file),
                    "text": redact(excerpt[:260]),
                }
            for nid in (r["src"], r["dst"]):
                if sid not in node_evidence[nid] and len(node_evidence[nid]) < 8:
                    node_evidence[nid].append(sid)
            ekey = (r["src"], r["dst"], r["relation"])
            if ekey not in edge_agg:
                edge_agg[ekey] = {
                    "source": r["src"],
                    "target": r["dst"],
                    "relation": r["relation"],
                    "sent": r["sent"],
                    "count": 0,
                    "sources": [],
                }
            edge_agg[ekey]["count"] += 1
            if len(edge_agg[ekey]["sources"]) < 6 and evidence_cache[sid] not in edge_agg[ekey]["sources"]:
                edge_agg[ekey]["sources"].append(evidence_cache[sid])

        # Cap to top 120 most-connected nodes so the graph stays crisp and fast
        ranked_ids = sorted(
            node_meta.keys(),
            key=lambda nid: len(node_evidence[nid]),
            reverse=True,
        )[:120]
        keep = set(ranked_ids)
        nodes = [
            {
                "id": nid,
                "kind": node_meta[nid][0],
                "label": node_meta[nid][1],
                "count": len(node_evidence[nid]),
                "sources": [evidence_cache[sid] for sid in node_evidence[nid]],
            }
            for nid in ranked_ids
        ]
        edges = [
            v for (s, d, _), v in edge_agg.items() if s in keep and d in keep
        ]
        return {
            "nodes": nodes,
            "edges": edges,
            "earliest": earliest,
            "latest": latest,
            "stats": {
                "nodes": len(nodes),
                "edges": len(edges),
                "evidence": total_evidence or 0,
            },
        }
