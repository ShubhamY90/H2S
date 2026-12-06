"""Semantic mutation operators (Python). Each Mutation is a small, local, behaviour-changing edit.

A mutant that the repo's own tests catch becomes a bug-fix task: the mutated file is the starting
state, the inverse edit is the reference solution, and the tests that flip are the verifier.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Mutation:
    file: str
    op: str
    line: int
    func: str
    start: int   # byte offsets into the file
    end: int
    new: bytes

    @property
    def key(self) -> str:
        return f"{self.file}:{self.line}:{self.op}:{self.start}"

    def apply(self, src: bytes) -> bytes:
        return src[: self.start] + self.new + src[self.end:]


CMP = {ast.Lt: ("<", "<="), ast.LtE: ("<=", "<"), ast.Gt: (">", ">="), ast.GtE: (">=", ">"),
       ast.Eq: ("==", "!="), ast.NotEq: ("!=", "=="), ast.Is: ("is", "is not"), ast.IsNot: ("is not", "is"),
       ast.In: ("in", "not in"), ast.NotIn: ("not in", "in")}


class _Collector(ast.NodeVisitor):
    def __init__(self, src: bytes, rel: str):
        self.src, self.rel = src, rel
        self.out: list[Mutation] = []
        self.stack: list[str] = []
        offs, pos = [0], 0
        for ln in src.split(b"\n"):
            pos += len(ln) + 1
            offs.append(pos)
        self.offs = offs

    # --- helpers -------------------------------------------------------
    def o(self, line, col):
        return self.offs[line - 1] + col

    def span(self, n):
        return self.o(n.lineno, n.col_offset), self.o(n.end_lineno, n.end_col_offset)

    def add(self, node, op, start, end, new: str):
        func = ".".join(self.stack) or "<module>"
        self.out.append(Mutation(self.rel, op, node.lineno, func, start, end, new.encode()))

    def between(self, a, b):
        """Source text between two sibling nodes (the operator token and parentheses)."""
        s, e = self.span(a)[1], self.span(b)[0]
        return s, e, self.src[s:e]

    # --- scopes --------------------------------------------------------
    def visit_FunctionDef(self, n):
        self.stack.append(n.name)
        self.generic_visit(n)
        self.stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, n):
        self.stack.append(n.name)
        self.generic_visit(n)
        self.stack.pop()

    # --- operators -----------------------------------------------------
    def visit_Compare(self, n):
        if len(n.ops) == 1 and n.lineno == n.end_lineno and type(n.ops[0]) in CMP:
            s, e, seg = self.between(n.left, n.comparators[0])
            old, new = CMP[type(n.ops[0])]
            if b"#" not in seg and b"\n" not in seg:
                m = re.search(rb"(?<![\w<>=!])" + re.escape(old.encode()) + rb"(?![\w<>=])", seg)
                if m:
                    self.add(n, f"cmp:{old}->{new}", s + m.start(), s + m.end(), new)
        self.generic_visit(n)

    def visit_BoolOp(self, n):
        old, new = (b"and", "or") if isinstance(n.op, ast.And) else (b"or", "and")
        for a, b in zip(n.values, n.values[1:]):
            if a.end_lineno == b.lineno:
                s, e, seg = self.between(a, b)
                m = re.search(rb"\b" + old + rb"\b", seg)
                if m:
                    self.add(n, f"bool:{old.decode()}->{new}", s + m.start(), s + m.end(), new)
        self.generic_visit(n)

    def visit_BinOp(self, n):
        if isinstance(n.op, (ast.Add, ast.Sub)) and n.lineno == n.end_lineno:
            if not any(isinstance(x, (ast.Constant, ast.JoinedStr)) and not (isinstance(x, ast.Constant) and isinstance(x.value, (int, float)))
                       for x in (n.left, n.right)):
                s, e, seg = self.between(n.left, n.right)
                tok = seg.strip(b" ()\t")
                if tok in (b"+", b"-"):
                    i = seg.index(tok)
                    self.add(n, f"arith:{tok.decode()}->{'-' if tok == b'+' else '+'}", s + i, s + i + 1,
                             "-" if tok == b"+" else "+")
        self.generic_visit(n)

    def visit_UnaryOp(self, n):
        if isinstance(n.op, ast.Not) and n.lineno == n.end_lineno:
            s, _ = self.span(n)
            os_, _ = self.span(n.operand)
            self.add(n, "not:remove", s, os_, "")
        self.generic_visit(n)

    def _negate(self, n, label):
        t = n.test
        if t.lineno == t.end_lineno and not isinstance(t.op if isinstance(t, ast.UnaryOp) else None, ast.Not):
            s, e = self.span(t)
            self.add(n, f"cond:negate-{label}", s, e, "not (" + self.src[s:e].decode() + ")")

    def visit_If(self, n):
        self._negate(n, "if")
        self.generic_visit(n)

    def visit_While(self, n):
        self._negate(n, "while")
        self.generic_visit(n)

    def visit_IfExp(self, n):
        self._negate(n, "ifexp")
        self.generic_visit(n)

    def visit_Constant(self, n):
        p = getattr(n, "_parent", None)
        if isinstance(n.value, bool) and isinstance(p, (ast.Return, ast.keyword)):
            s, e = self.span(n)
            self.add(n, f"bool-const:{n.value}", s, e, str(not n.value))
        elif isinstance(n.value, int) and not isinstance(n.value, bool) and n.lineno == n.end_lineno:
            gp = p
            if isinstance(gp, (ast.Compare, ast.Subscript, ast.Slice)) or (
                    isinstance(gp, ast.Call) and isinstance(gp.func, ast.Name) and gp.func.id == "range"):
                s, e = self.span(n)
                self.add(n, "const:+1", s, e, str(n.value + 1))
                if n.value > 0:
                    self.add(n, "const:-1", s, e, str(n.value - 1))
        self.generic_visit(n)

    def visit_Return(self, n):
        v = n.value
        if v is not None and not (isinstance(v, ast.Constant) and v.value is None) and v.lineno == v.end_lineno:
            s, e = self.span(v)
            self.add(n, "return:none", s, e, "None")
        self.generic_visit(n)


def python_candidates(path: Path, rel: str) -> list[Mutation]:
    src = path.read_bytes()
    tree = ast.parse(src)
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            child._parent = parent
    c = _Collector(src, rel)
    c.visit(tree)
    ok = []
    for m in c.out:
        try:
            ast.parse(m.apply(src))
            ok.append(m)
        except SyntaxError:
            pass
    return ok
