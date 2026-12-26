from app.db.models import Fact, Entity
from app.memory.graph_store import snapshot
from app.memory.retriever import retrieve
from app.demo import seed, reset


def test_evolution(store):
    def add(day, name):
        return store.save(
            Fact(
                content="Chọn cơ sở dữ liệu " + name,
                topic="DB",
                memory_type="decision",
                occurred_at=f"2025-01-{day:02d}T08:00",
                entities=[Entity(name="Tấm"), Entity(name=name)],
            )
        )

    new = add(3, "SQLite")
    old = add(1, "Neo4j")
    mid = add(2, "PostgreSQL")
    rows = store.timeline()
    assert rows[2]["valid_until"] == mid["occurred_at"]
    assert rows[1]["superseded_by_id"] == new["id"]
    assert rows[1]["ingested_at"] > rows[1]["occurred_at"]
    assert retrieve(store, "co so du lieu", as_of="2025-01-01")[0]["id"] == old["id"]
    assert {n["name"] for n in snapshot(store, "2025-01-02")["nodes"]} == {"Tấm", "PostgreSQL"}
    assert len(snapshot(store)["evolution"]) == 2
    store.delete(mid["id"])
    assert store.timeline()[-1]["superseded_by_id"] == new["id"]
    store.delete(new["id"])
    assert not store.timeline()[0]["valid_until"]


def test_demo_isolation(store):
    f = Fact(content="Việc riêng", memory_type="decision", topic="co so du lieu do an")
    store.save(f)
    assert seed(store)["count"] == 38
    assert seed(store)["count"] == 0
    assert len(store.documents()) == 3
    reset(store)
    assert len(store.timeline()) == 1 and not store.timeline()[0]["valid_until"]
    assert not list(store.vault.iterdir())
