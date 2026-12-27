"""B-Tree, one node per page. The root page id never changes."""
from bisect import bisect_left

T = 4  # minimum degree: 3..7 keys per non-root node

def empty():
    return {"k": [], "v": [], "c": []}

class BTree:
    def __init__(self, pager, root):
        self.p, self.root = pager, root

    def search(self, key):
        n = self.p.read(self.root)
        while True:
            i = bisect_left(n["k"], key)
            if i < len(n["k"]) and n["k"][i] == key:
                return n["v"][i]
            if not n["c"]:
                return None
            n = self.p.read(n["c"][i])

    def insert(self, key, val):
        if self.search(key) is not None:
            raise ValueError(f"duplicate primary key: {key}")
        pid, n = self.root, self.p.read(self.root)
        if len(n["k"]) == 2 * T - 1:
            n = {"k": [], "v": [], "c": [self.p.alloc(n)]}
            self._split(pid, n, 0)
        while n["c"]:
            i = bisect_left(n["k"], key)
            child = self.p.read(n["c"][i])
            if len(child["k"]) == 2 * T - 1:
                self._split(pid, n, i)
                i += key > n["k"][i]
                child = self.p.read(n["c"][i])
            pid, n = n["c"][i], child
        i = bisect_left(n["k"], key)
        n["k"].insert(i, key)
        n["v"].insert(i, val)
        self.p.write(pid, n)

    def _split(self, pid, parent, i):
        cid = parent["c"][i]
        ch = self.p.read(cid)
        right = {"k": ch["k"][T:], "v": ch["v"][T:], "c": ch["c"][T:]}
        parent["k"].insert(i, ch["k"][T - 1])
        parent["v"].insert(i, ch["v"][T - 1])
        parent["c"].insert(i + 1, self.p.alloc(right))
        self.p.write(cid, {"k": ch["k"][:T - 1], "v": ch["v"][:T - 1], "c": ch["c"][:T]})
        self.p.write(pid, parent)

    def delete(self, key):
        if self.search(key) is None:
            return False
        self._delete(self.root, key)
        n = self.p.read(self.root)
        if not n["k"] and n["c"]:  # tree gets shorter
            child = n["c"][0]
            self.p.write(self.root, self.p.read(child))
            self.p.free(child)
        return True

    def _delete(self, pid, key):
        n = self.p.read(pid)
        i = bisect_left(n["k"], key)
        found = i < len(n["k"]) and n["k"][i] == key
        if not n["c"]:
            n["k"].pop(i)
            n["v"].pop(i)
            self.p.write(pid, n)
            return
        if found:
            for side, end in ((i, -1), (i + 1, 0)):  # predecessor, successor
                if len(self.p.read(n["c"][side])["k"]) >= T:
                    m = self.p.read(n["c"][side])
                    while m["c"]:
                        m = self.p.read(m["c"][end])
                    n["k"][i], n["v"][i] = m["k"][end], m["v"][end]
                    self.p.write(pid, n)
                    return self._delete(n["c"][side], n["k"][i])
            self._merge(pid, n, i)
        elif len(self.p.read(n["c"][i])["k"]) < T:
            i = self._fill(pid, n, i)
        self._delete(n["c"][i], key)

    def _fill(self, pid, n, i):
        """Borrow from a sibling, or merge, so child i has at least T keys."""
        for j, sep, take, put in ((i - 1, i - 1, -1, 0), (i + 1, i, 0, None)):
            if not 0 <= j < len(n["c"]):
                continue
            sib = self.p.read(n["c"][j])
            if len(sib["k"]) < T:
                continue
            ch = self.p.read(n["c"][i])
            for f in ("k", "v"):
                ch[f].insert(len(ch[f]) if put is None else put, n[f][sep])
                n[f][sep] = sib[f].pop(take)
            if sib["c"]:
                ch["c"].insert(len(ch["c"]) if put is None else put, sib["c"].pop(take))
            for p, node in ((n["c"][i], ch), (n["c"][j], sib), (pid, n)):
                self.p.write(p, node)
            return i
        i = min(i, len(n["c"]) - 2)
        self._merge(pid, n, i)
        return i

    def _merge(self, pid, n, i):
        left, right = self.p.read(n["c"][i]), self.p.read(n["c"][i + 1])
        left["k"] += [n["k"].pop(i)] + right["k"]
        left["v"] += [n["v"].pop(i)] + right["v"]
        left["c"] += right["c"]
        self.p.free(n["c"].pop(i + 1))
        self.p.write(n["c"][i], left)
        self.p.write(pid, n)

    def items(self, pid=None):
        n = self.p.read(self.root if pid is None else pid)
        for i, (k, v) in enumerate(zip(n["k"], n["v"])):
            if n["c"]:
                yield from self.items(n["c"][i])
            yield k, v
        if n["c"]:
            yield from self.items(n["c"][-1])

    def drop(self, pid=None):
        pid = self.root if pid is None else pid
        for c in self.p.read(pid)["c"]:
            self.drop(c)
        self.p.free(pid)
