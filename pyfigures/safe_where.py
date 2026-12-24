"""Row filters (``where``) of plots and tables, checked before pandas sees them.

A filter is a pandas query ('day == 14', "sex == 'male'", '`cell type` in ["a", "b"]').
pandas runs it with engine='python', which also evaluates calls, attributes and
``@`` names: a recipe or a .pyf from someone else could run code through it
without the script consent (review 2026-12-17). Only what a row filter needs is
accepted: column names, numbers, strings, lists, comparisons, and / or / not,
& | ~, and + - * / % //. Anything else is refused with what was refused.
"""
from __future__ import annotations

import ast
import io
import re
import tokenize

MAX_LENGTH = 1000

_CMP = (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn)
_BIN = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.FloorDiv, ast.BitAnd, ast.BitOr)
_UNARY = (ast.Not, ast.USub, ast.UAdd, ast.Invert)
# a name between backticks, or a whole string: whichever starts first
_QUOTED = re.compile(r"`([^`\n]*)`|'[^'\n]*'|\"[^\"\n]*\"")
# what runs something, in a filter that does not parse: x(, x[ or x.y
_CALLS = re.compile(r"(?:(?!\b(?:and|or|not|in)\b)\b[^\W\d]\w*|[\])}])\s*[(\[]|[^\W\d]\w*\s*\.|[\])}]\s*\.")


class UnsafeWhere(ValueError):
    """The filter holds something a row filter does not need (a call, an attribute...)."""


def _without_backticks(expr: str) -> str:
    """`column name` (pandas' quoting of names with spaces) -> a plain placeholder name.
    A backtick inside a string is refused: what stands between two of them was taken for
    a name and never checked, while pandas ran it."""
    if "`" not in expr:
        return expr
    if "\\" in expr or "\n" in expr.strip() or "'''" in expr or '"""' in expr:
        raise UnsafeWhere("a backtick with a backslash, a line break or a triple quote is not allowed "
                          "in a row filter")
    count = iter(range(10 ** 6))

    def name(m):
        if m.group(1) is not None:
            return f"__col{next(count)}__"
        if "`" in m.group(0):
            raise UnsafeWhere("a backtick inside a text is not allowed in a row filter")
        return m.group(0)
    return _QUOTED.sub(name, expr)


def _check_tokens(expr: str):
    """'@name' (a Python variable inside pandas' query) is refused here: once parsed,
    'a == @b' would read as a matrix product and look harmless."""
    try:
        for tok in tokenize.generate_tokens(io.StringIO(expr).readline):
            if tok.type == tokenize.OP and tok.string in ("@", "@=", ":=", "->", "**", "**="):
                raise UnsafeWhere(f"'{tok.string}' is not allowed in a row filter")
    except tokenize.TokenError:
        pass                                   # the parser reports it better


def _check_node(node, placeholders: set):
    if isinstance(node, ast.Expression):
        return _check_node(node.body, placeholders)
    if isinstance(node, ast.BoolOp):
        for v in node.values:
            _check_node(v, placeholders)
        return
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, _UNARY):
        return _check_node(node.operand, placeholders)
    if isinstance(node, ast.BinOp) and isinstance(node.op, _BIN):
        _check_node(node.left, placeholders)
        return _check_node(node.right, placeholders)
    if isinstance(node, ast.Compare) and all(isinstance(op, _CMP) for op in node.ops):
        _check_node(node.left, placeholders)
        for c in node.comparators:
            _check_node(c, placeholders)
        return
    if isinstance(node, ast.Name):
        if node.id.startswith("__") and node.id not in placeholders:
            raise UnsafeWhere(f"the name {node.id!r} is not a column")
        return
    if isinstance(node, ast.Constant) and isinstance(node.value, (str, int, float, bool, type(None))):
        return
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        for e in node.elts:
            _check_node(e, placeholders)
        return
    what = {ast.Call: "a function call", ast.Attribute: "an attribute (x.y)",
            ast.Subscript: "an index (x[...])", ast.Lambda: "a lambda",
            ast.ListComp: "a comprehension", ast.GeneratorExp: "a comprehension",
            ast.IfExp: "an if-expression", ast.JoinedStr: "an f-string"}.get(type(node), type(node).__name__)
    raise UnsafeWhere(f"{what} is not allowed in a row filter")


def check_where(expr) -> str | None:
    """None when *expr* is a plain row filter, else why it is refused."""
    if expr in (None, ""):
        return None
    if not isinstance(expr, str):
        return "a row filter is text, e.g. 'day == 14'"
    if len(expr) > MAX_LENGTH:
        return f"a row filter is at most {MAX_LENGTH} characters"
    try:
        text = _without_backticks(expr)
        placeholders = set(re.findall(r"__col\d+__", text))
        _check_tokens(text)
        tree = ast.parse(text.strip(), mode="eval")
        _check_node(tree, placeholders)
    except UnsafeWhere as e:
        return (f"{e}: a row filter compares columns with values, e.g. 'day == 14', "
                f"\"sex == 'male'\", 'area > 2 and genotype in [\"WT\", \"KO\"]'")
    except SyntaxError as e:
        return f"the row filter is not valid ({e.msg})"
    return None


def unsafe_reason(expr) -> str | None:
    """Why *expr* is refused as code, or None. A filter that is only mistyped ('day ==')
    is left to pandas, whose message (with the table's columns) says more, unless it
    holds a call or an attribute: pandas may read, and run, what Python does not parse."""
    why = check_where(expr)
    if why and why.startswith("the row filter is not valid"):
        plain = _QUOTED.sub(lambda m: "0", expr)
        return why if "\\" in expr or "\n" in expr.strip() or _CALLS.search(plain) else None
    return why


def unsafe_wheres(settings) -> list[str]:
    """Why each 'where' of *settings* is refused, nested ones included (the right-hand
    axis of a plot, y2, has its own); [] when all are plain filters."""
    if isinstance(settings, dict):
        found = [check_where(v) for k, v in settings.items() if k == "where"]
        children = settings.values()
    elif isinstance(settings, (list, tuple)):
        found, children = [], settings
    else:
        return []
    return [w for w in found if w] + [w for c in children for w in unsafe_wheres(c)]


def ensure_where(expr):
    """*expr* unchanged unless it holds code (UnsafeWhere); a mistyped filter is left
    to pandas, which reports it with the table's columns."""
    why = unsafe_reason(expr)
    if why:
        raise UnsafeWhere(why)
    return expr
