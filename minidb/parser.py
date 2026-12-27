"""Lexer and recursive-descent parser."""
import re

TOKEN = re.compile(r"\s*(?:(?P<num>-?\d+(?:\.\d+)?)|(?P<str>'(?:[^']|'')*')|"
                   r"(?P<word>[A-Za-z_]\w*)|(?P<op><=|>=|!=|[=<>(),*;]))")

def lex(sql):
    out, pos, sql = [], 0, sql.rstrip()
    while pos < len(sql):
        m = TOKEN.match(sql, pos)
        if not m:
            raise ValueError(f"unexpected character at position {pos}")
        kind, text = m.lastgroup, m[m.lastgroup]
        if kind == "num":
            out.append(("lit", float(text) if "." in text else int(text)))
        elif kind == "str":
            out.append(("lit", text[1:-1].replace("''", "'")))
        else:
            out.append((kind, text))
        pos = m.end()
    return out

class Parser:
    def __init__(self, sql):
        self.t, self.i = lex(sql), 0

    def accept(self, word):
        if self.i < len(self.t) and self.t[self.i][0] != "lit" and self.t[self.i][1].upper() == word:
            self.i += 1
            return True
        return False

    def expect(self, *words):
        for w in words:
            if not self.accept(w):
                raise ValueError(f"expected {w}")

    def take(self, kind):
        if self.i >= len(self.t) or self.t[self.i][0] != kind:
            raise ValueError(f"expected {'name' if kind == 'word' else 'value'}")
        self.i += 1
        return self.t[self.i - 1][1]

    def name(self):
        return self.take("word").lower()

    def value(self):
        return None if self.accept("NULL") else self.take("lit")

    def many(self, fn):
        out = [fn()]
        while self.accept(","):
            out.append(fn())
        return out

    def parens(self, fn):
        self.expect("(")
        out = self.many(fn)
        self.expect(")")
        return out

    def column(self):
        name, typ = self.name(), self.name().upper()
        if typ not in ("INT", "FLOAT", "TEXT"):
            raise ValueError(f"unknown type {typ}")
        pk = self.accept("PRIMARY")
        if pk:
            self.expect("KEY")
        return [name, typ, pk]

    def where(self):
        return self.expr() if self.accept("WHERE") else None

    def expr(self):
        left = self.term()
        while self.accept("OR"):
            left = ("or", left, self.term())
        return left

    def term(self):
        left = self.factor()
        while self.accept("AND"):
            left = ("and", left, self.factor())
        return left

    def factor(self):
        if self.accept("("):
            e = self.expr()
            self.expect(")")
            return e
        col, op = self.name(), self.take("op")
        if op not in ("=", "!=", "<", "<=", ">", ">="):
            raise ValueError(f"bad operator {op}")
        return (op, col, self.value())

    def assign(self):
        col = self.name()
        self.expect("=")
        return col, self.value()

    def parse(self):
        s = {}
        if self.accept("CREATE"):
            self.expect("TABLE")
            s = {"op": "create", "table": self.name(), "cols": self.parens(self.column)}
        elif self.accept("INSERT"):
            self.expect("INTO")
            s = {"op": "insert", "table": self.name(), "cols": None}
            if not self.accept("VALUES"):
                s["cols"] = self.parens(self.name)
                self.expect("VALUES")
            s["values"] = self.parens(self.value)
        elif self.accept("SELECT"):
            cols = None if self.accept("*") else self.many(self.name)
            self.expect("FROM")
            s = {"op": "select", "cols": cols, "table": self.name(), "where": self.where()}
        elif self.accept("DELETE"):
            self.expect("FROM")
            s = {"op": "delete", "table": self.name(), "where": self.where()}
        elif self.accept("UPDATE"):
            s = {"op": "update", "table": self.name()}
            self.expect("SET")
            s["set"] = self.many(self.assign)
            s["where"] = self.where()
        elif self.accept("ALTER"):
            self.expect("TABLE")
            s = {"op": "alter", "table": self.name()}
            if self.accept("ADD"):
                self.accept("COLUMN")
                s["add"] = self.column()
            else:
                self.expect("DROP")
                self.accept("COLUMN")
                s["drop"] = self.name()
        else:
            raise ValueError("unsupported statement")
        self.accept(";")
        if self.i != len(self.t):
            raise ValueError("unexpected text after statement")
        return s
