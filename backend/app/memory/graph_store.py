import re
import networkx as nx

from app.db.models import stamp
from app.memory.embeddings import fold


def snapshot(store, as_of=None):
    at = stamp(as_of, end=True)
    with store.connect() as db:
        db.execute("BEGIN")
        active = "m.valid_from<=? AND (m.valid_until IS NULL OR m.valid_until>?)"
        nodes = {}
        for r in db.execute(
            f"""SELECT e.*,me.memory_id FROM mentions me JOIN entities e ON e.id=me.entity_id
        JOIN memories m ON m.id=me.memory_id WHERE {active} ORDER BY e.id""",
            (at, at),
        ):
            nodes.setdefault(
                r["id"], dict(id=r["id"], name=r["name"], kind=r["kind"], memories=[])
            )["memories"].append(r["memory_id"])
        edges = [
            dict(r)
            for r in db.execute(
                f"""SELECT r.*,m.valid_from,m.valid_until FROM relations r
        JOIN memories m ON m.id=r.memory_id WHERE {active}""",
                (at, at),
            )
        ]
        evolution = [
            dict(r)
            for r in db.execute(
                """SELECT superseded_by_id AS source,id AS target,
        'SUPERSEDES' AS relation FROM memories WHERE valid_until<=?""",
                (at,),
            )
        ]
    return dict(nodes=list(nodes.values()), edges=edges, evolution=evolution)


def proximity(graph, query):
    network = nx.Graph()
    network.add_nodes_from(n["id"] for n in graph["nodes"])
    network.add_edges_from((e["source"], e["target"]) for e in graph["edges"])
    # Exact accents for people keep "An" separate from "đồ án".
    seeds = []
    for node in graph["nodes"]:
        normalise = str.casefold if node["kind"] == "person" else fold
        name = normalise(node["name"])
        if name != "mình" and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", normalise(query)):
            seeds.append(node["id"])
    if not seeds:
        return {}
    dist = nx.multi_source_dijkstra_path_length(network, seeds, cutoff=2)
    # Personalized PageRank restricted to the two-hop neighbourhood.
    sub = network.subgraph(dist)
    seed = {i: 1 / len(seeds) if i in seeds else 0 for i in sub}
    rank = seed
    for _ in range(10):
        rank = {
            i: 0.25 * seed[i] + 0.75 * sum(rank[j] / sub.degree(j) for j in sub[i]) for i in sub
        }
    scores = {}
    for n in graph["nodes"]:
        i = n["id"]
        if i in dist:
            for mid in n["memories"]:
                scores[mid] = max(scores.get(mid, 0), min(1, 1 / (1 + dist[i]) + rank[i]))
    return scores
