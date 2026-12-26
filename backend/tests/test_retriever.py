from datetime import timedelta
from app.db.models import Fact, Entity, now
from app.memory.retriever import retrieve
from app.demo import seed


def test_demo(store):
    seed(store)
    top = retrieve(
        store,
        "Trước đây mình từng định dùng cơ sở dữ liệu gì cho đồ án, và sau đó vì sao mình đổi?",
        k=3,
    )
    assert any("SQLite" in r["content"] for r in top)
    assert any("PostgreSQL" in r["content"] for r in top)
    assert all(not r["valid_until"] for r in retrieve(store, "cơ sở dữ liệu"))
    assert any(r["access_count"] for r in store.timeline())


def test_two_hops(store):
    for a, b in [("FPT", "Minh"), ("Minh", "Hà"), ("Hà", "Dune")]:
        store.save(Fact(content=a + " + " + b, entities=[Entity(name=a), Entity(name=b)]))
    assert any("Dune" in r["content"] for r in retrieve(store, "FPT", k=3))


def test_time_filter(store):
    store.save(Fact(content="Đi học", occurred_at=now() - timedelta(days=1)))
    store.save(Fact(content="Đi học hôm nay"))
    assert [r["content"] for r in retrieve(store, "Hôm qua đi học?")] == ["Đi học"]
