"""Fixed-size pages in one file. Writes stay in memory until commit()."""
import json, os

PAGE = 4096

class Pager:
    def __init__(self, path):
        self.file = open(path, "r+b" if os.path.exists(path) else "w+b")
        self.dirty = {}
        if os.path.getsize(path) == 0:
            self.write(0, {"npages": 1, "free": 0, "tables": {}})
            self.commit()

    def read(self, pid):
        if pid in self.dirty:
            raw = self.dirty[pid]
        else:
            self.file.seek(pid * PAGE)
            raw = self.file.read(PAGE)
        return json.loads(raw.rstrip(b"\0"))

    def write(self, pid, obj):
        raw = json.dumps(obj, separators=(",", ":")).encode()
        if len(raw) > PAGE:
            raise ValueError("page overflow (too many tables or columns)")
        self.dirty[pid] = raw

    def alloc(self, obj):
        meta = self.read(0)
        pid = meta["free"]
        if pid:
            meta["free"] = self.read(pid)["next"]
        else:
            pid = meta["npages"]
            meta["npages"] += 1
        self.write(0, meta)
        self.write(pid, obj)
        return pid

    def free(self, pid):
        meta = self.read(0)
        self.write(pid, {"next": meta["free"]})
        meta["free"] = pid
        self.write(0, meta)

    def commit(self):
        for pid, raw in sorted(self.dirty.items()):
            self.file.seek(pid * PAGE)
            self.file.write(raw.ljust(PAGE, b"\0"))
        self.file.flush()
        os.fsync(self.file.fileno())
        self.dirty.clear()

    def rollback(self):
        self.dirty.clear()

    def close(self):
        self.file.close()
