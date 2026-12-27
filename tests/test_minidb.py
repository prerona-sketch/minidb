import random
import pytest
from fastapi.testclient import TestClient
from minidb.api import create_app
from minidb.btree import BTree, T, empty
from minidb.engine import Database
from minidb.pager import Pager

def depths(p, pid, root=True, d=0):
    n = p.read(pid)
    assert len(n["k"]) <= 2 * T - 1 and (root or len(n["k"]) >= T - 1)
    if not n["c"]:
        return {d}
    assert len(n["c"]) == len(n["k"]) + 1
    return set().union(*(depths(p, c, False, d + 1) for c in n["c"]))

def test_btree_random(tmp_path):
    p = Pager(str(tmp_path / "t.db"))
    t, ref, rnd = BTree(p, p.alloc(empty())), {}, random.Random(1)
    for step in range(6000):
        k = rnd.randrange(400)
        if k in ref and rnd.random() < 0.7:
            assert t.delete(k)
            del ref[k]
        elif k not in ref:
            t.insert(k, [k])
            ref[k] = [k]
        if step % 200 == 0:
            assert list(t.items()) == sorted(ref.items())
            assert len(depths(p, t.root)) == 1
    for k in list(ref):
        t.delete(k)
    assert list(t.items()) == []

def test_sql(tmp_path):
    path = str(tmp_path / "s.db")
    db = Database(path)
    db.execute("CREATE TABLE u (id INT PRIMARY KEY, name TEXT)")
    for i in range(100):
        db.execute(f"INSERT INTO u VALUES ({i}, 'n{i}')")
    assert db.execute("SELECT name FROM u WHERE id = 42")["plan"] == "index"
    db.execute("ALTER TABLE u ADD COLUMN age INT")
    assert db.execute("UPDATE u SET age = 20 WHERE id < 10")["affected"] == 10
    assert db.execute("DELETE FROM u WHERE id >= 50 OR name = 'n0'")["affected"] == 51
    db.execute("ALTER TABLE u DROP COLUMN name")
    db.close()
    db = Database(path)
    assert db.execute("SELECT * FROM u WHERE id = 5")["rows"] == [[5, 20]]
    assert len(db.execute("SELECT * FROM u")["rows"]) == 49
    with pytest.raises(ValueError):
        db.execute("UPDATE u SET id = 1")  # duplicate key: rolled back
    assert len(db.execute("SELECT * FROM u")["rows"]) == 49
    for bad in ["DROP u", "SELECT * FROM x", "INSERT INTO u VALUES ('a', 1)", "SELECT $"]:
        with pytest.raises(ValueError):
            db.execute(bad)

def test_api(tmp_path):
    c = TestClient(create_app(str(tmp_path / "a.db")))
    assert c.post("/query", json={"sql": "CREATE TABLE t (a TEXT)"}).status_code == 200
    c.post("/query", json={"sql": "INSERT INTO t VALUES ('it''s')"})
    assert c.post("/query", json={"sql": "SELECT * FROM t"}).json()["rows"] == [["it's"]]
    assert c.post("/query", json={"sql": "nope"}).status_code == 400
    assert "t" in c.get("/tables").json()
