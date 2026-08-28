import time
from app.services.cache import TTLCacheWrapper


def test_make_key_is_deterministic():
    c = TTLCacheWrapper()
    k1 = c.make_key("sources", {"lang": "id", "page": 1})
    k2 = c.make_key("sources", {"page": 1, "lang": "id"})
    assert k1 == k2


def test_get_set_round_trip():
    c = TTLCacheWrapper()
    c.set("k", {"v": 1}, ttl_seconds=60)
    assert c.get("k") == {"v": 1}


def test_ttl_expires():
    c = TTLCacheWrapper()
    c.set("k", "v", ttl_seconds=1)
    time.sleep(1.1)
    assert c.get("k") is None


def test_invalidate_prefix():
    c = TTLCacheWrapper()
    c.set("sources:1", "a", ttl_seconds=60)
    c.set("sources:2", "b", ttl_seconds=60)
    c.set("manga:1", "c", ttl_seconds=60)
    n = c.invalidate_prefix("sources:")
    assert n == 2
    assert c.get("sources:1") is None
    assert c.get("sources:2") is None
    assert c.get("manga:1") == "c"


def test_maxsize_eviction():
    c = TTLCacheWrapper(maxsize=2)
    c.set("a", 1, ttl_seconds=60)
    c.set("b", 2, ttl_seconds=60)
    c.set("c", 3, ttl_seconds=60)
    assert c.get("c") == 3
