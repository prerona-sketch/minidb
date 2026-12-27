"""Executes parsed statements. Each statement commits or rolls back."""
import json, operator
from .btree import BTree, empty
from .pager import Pager
from .parser import Parser

OPS = {"=": operator.eq, "!=": operator.ne, "<": operator.lt,
       "<=": operator.le, ">": operator.gt, ">=": operator.ge}
TYPES = {"INT": int, "FLOAT": (int, float), "TEXT": str}
MAX_ROW, MAX_KEY = 400, 64

def matches(w, row):
    if w is None:
        return True
    if w[0] == "and":
        return matches(w[1], row) and matches(w[2], row)
    if w[0] == "or":
        return matches(w[1], row) or matches(w[2], row)
    op, col, val = w
    if col not in row:
        raise ValueError(f"no column {col}")
    if row[col] is None or val is None:
        return False
    if isinstance(row[col], str) != isinstance(val, str):
        raise ValueError(f"type mismatch on {col}")
    return OPS[op](row[col], val)

def key_lookup(w, pk):
    """Return the value if WHERE pins the primary key, else None."""
    if not w or not pk:
        return None
    if w[0] == "and":
        a = key_lookup(w[1], pk)
        return a if a is not None else key_lookup(w[2], pk)
    return w[2] if w[0] == "=" and w[1] == pk else None

def check(cols, names, values):
    for n in names:
        if n not in [c[0] for c in cols]:
            raise ValueError(f"no column {n}")
    for (name, typ, pk) in cols:
        v = values.get(name)
        if v is None:
            if pk:
                raise ValueError("primary key cannot be NULL")
        elif not isinstance(v, TYPES[typ]):
            raise ValueError(f"{name} expects {typ}")
        if pk and len(json.dumps(v)) > MAX_KEY:
            raise ValueError("primary key too long")
    row = [values.get(c[0]) for c in cols]
    if len(json.dumps(row)) > MAX_ROW:
        raise ValueError("row too large")
    return row

class Database:
    def __init__(self, path):
        self.pager = Pager(path)

    def close(self):
        self.pager.close()

    def tables(self):
        return {n: [{"name": c[0], "type": c[1], "primary_key": c[2]} for c in t["cols"]]
                for n, t in self.pager.read(0)["tables"].items()}

    def execute(self, sql):
        try:
            result = self._run(Parser(sql).parse())
            self.pager.commit()
            return result
        except Exception:
            self.pager.rollback()
            raise

    def _save(self, name, table):
        meta = self.pager.read(0)
        meta["tables"][name] = table
        self.pager.write(0, meta)

    def _run(self, s):
        name = s["table"]
        table = self.pager.read(0)["tables"].get(name)
        if s["op"] == "create":
            if table:
                raise ValueError("table already exists")
            names = [c[0] for c in s["cols"]]
            if len(set(names)) != len(names) or sum(c[2] for c in s["cols"]) > 1:
                raise ValueError("duplicate column or primary key")
            root = self.pager.alloc(empty())
            self._save(name, {"cols": s["cols"], "root": root, "next": 1})
            return {"affected": 0}
        if not table:
            raise ValueError(f"no table {name}")
        cols, tree = table["cols"], BTree(self.pager, table["root"])
        names = [c[0] for c in cols]
        pk = next((c[0] for c in cols if c[2]), None)

        if s["op"] == "insert":
            target = s["cols"] or names
            if len(target) != len(s["values"]) or len(set(target)) != len(target):
                raise ValueError("column and value count mismatch")
            values = dict(zip(target, s["values"]))
            row = check(cols, target, values)
            tree.insert(values[pk] if pk else table["next"], row)
            table["next"] += 1
            self._save(name, table)
            return {"affected": 1}
        if s["op"] == "alter":
            return self._alter(s, name, table, tree)

        key = key_lookup(s["where"], pk)
        if key is not None:
            if isinstance(key, str) != (cols[names.index(pk)][1] == "TEXT"):
                raise ValueError(f"type mismatch on {pk}")
            row = tree.search(key)
            found = [] if row is None else [(key, row)]
        else:
            found = tree.items()
        hits = [(k, dict(zip(names, r))) for k, r in found]
        hits = [(k, r) for k, r in hits if matches(s["where"], r)]

        if s["op"] == "select":
            out = s["cols"] or names
            if any(c not in names for c in out):
                raise ValueError("unknown column")
            return {"columns": out, "rows": [[r[c] for c in out] for _, r in hits],
                    "plan": "index" if key is not None else "scan"}
        if s["op"] == "delete":
            for k, _ in hits:
                tree.delete(k)
        else:
            changes = dict(s["set"])
            new = [(k, {**r, **changes}) for k, r in hits]
            rows = [(r[pk] if pk else k, check(cols, changes, r)) for k, r in new]
            for k, _ in hits:
                tree.delete(k)
            for k, row in rows:
                tree.insert(k, row)
        return {"affected": len(hits)}

    def _alter(self, s, name, table, tree):
        cols = table["cols"]
        names = [c[0] for c in cols]
        rows = list(tree.items())
        if "add" in s:
            if s["add"][0] in names or s["add"][2]:
                raise ValueError("column exists or is a new primary key")
            cols.append(s["add"])
            rows = [(k, r + [None]) for k, r in rows]
        else:
            if s["drop"] not in names:
                raise ValueError("no such column")
            i = names.index(s["drop"])
            if cols[i][2] or len(cols) == 1:
                raise ValueError("cannot drop this column")
            cols.pop(i)
            rows = [(k, r[:i] + r[i + 1:]) for k, r in rows]
        for k, r in rows:
            if len(json.dumps(r)) > MAX_ROW:
                raise ValueError("row too large")
            tree.delete(k)
            tree.insert(k, r)
        self._save(name, table)
        return {"affected": len(rows)}
