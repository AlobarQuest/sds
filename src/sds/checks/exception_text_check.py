"""Check that no code branches on an exception's text.

A message is for a person. Code that reads meaning out of it, by comparing it, matching its start
or end, or running a pattern over it, breaks when the words change. The exception should hold the
meaning in a typed field, and the code should match on that.

For a name that an `except ... as` binds, or a parameter typed as an exception, the check flags
`str(name)`, `repr(name)`, `name.args` and what is taken from it, `name.message`, and a name
assigned from one of them, when it is used in a comparison (`==`, `!=`, `in`, `not in`), as a
`match` subject, in `.startswith` or `.endswith`, or as an argument of a call of `re` or of a
pattern's `search`, `match`, `fullmatch`, `findall`, `finditer`, `sub`, `subn`, or `split`.
Passing the text along, into a reason, a log, or a message, isn't flagged, and neither is a
comparison with a number, `None`, or another constant that isn't text.

A nested function, lambda, class, or comprehension that binds the name again, as a parameter, an
assignment, or a target, doesn't inherit it. The limits: a call that gets the text some other way,
such as `getattr(e, "args")`, isn't followed, and an attribute that isn't text, such as
`errno.ENOENT` in `e.args[0] == errno.ENOENT`, is flagged all the same.

A line may be excused by a marker on it, or alone on the line above it:

    # text-branch: <reason>; expires <YYYY-MM-DD>; approved by <who> <YYYY-MM-DD>

The marker is the exception, so it moves with its line. It fails on the day after it expires, when
it gives no reason or no approval date, when it expires more than 90 days after its approval,
when it can't be read, and when it excuses nothing. A marker is on a line, not in a list of files,
so that an exception can't outlive the code it was given for.
"""

import ast
import io
import re
import tokenize
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.tree import files_in, text_of

FIX = "branches on an exception's text; give the exception a typed field and match on that"
MARKER = "text-branch:"
LONGEST_EXCEPTION = timedelta(days=90)
_PARTS = re.compile(
    rf"#\s*{MARKER}\s*(?P<reason>[^;]*?)\s*"
    r"(?:;\s*expires\s+(?P<expires>[^;]*?)\s*)?"
    r"(?:;\s*approved by\b\s*(?P<approval>.*?)\s*)?$"
)
_APPROVAL = re.compile(r"(?P<who>.+?)\s+(?P<on>\d{4}-\d{2}-\d{2})$")
_TEXT_METHODS = frozenset({"startswith", "endswith"})
_PATTERN_METHODS = frozenset(
    {"search", "match", "fullmatch", "findall", "finditer", "sub", "subn", "split"}
)
_COMPARES = (ast.Eq, ast.NotEq, ast.In, ast.NotIn)
_NEW_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def _date(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text or "")
    except ValueError:
        return None


@dataclass(frozen=True)
class _Marker:
    reason: str
    expires: date | None
    approver: bool
    approved: date | None

    def problem(self, today: date) -> str | None:
        if not self.reason:
            return "gives no reason"
        if self.expires is None:
            return "has no expiry date"
        if not self.approver:
            return "isn't approved"
        if self.approved is None:
            return "has no approval date"
        if self.expires > self.approved + LONGEST_EXCEPTION:
            return f"expires more than {LONGEST_EXCEPTION.days} days after its approval"
        if today > self.expires:
            return f"expired on {self.expires.isoformat()}"
        return None


def check_exception_text(root: Path, today: date | None = None) -> Found:
    today = today or date.today()
    files = [path for path in files_in(root) if path.suffix == ".py"]
    problems: list[str] = []
    for path in files:
        problems += _problems_in(path, text_of(root, path), today)
    return Found(len(files), "files of Python", tuple(problems))


def _problems_in(path: Path, source: str, today: date) -> list[str]:
    try:
        tree = ast.parse(source)
        markers, malformed = _markers_in(source)
    except (SyntaxError, tokenize.TokenError) as error:
        raise CouldntCheckError(f"{path} can't be read as Python: {error}") from error
    # Not splitlines, which also breaks at a form feed and other marks that the tokenizer doesn't.
    lines = source.split("\n")
    problems = [f"{path}:{number} its exception is malformed" for number in malformed]
    used: set[int] = set()
    for line in sorted(set(_branches(tree))):
        number = _marker_line(markers, lines, line)
        if number is None:
            problems.append(f"{path}:{line} {FIX}")
            continue
        used.add(number)
        if (reason := markers[number].problem(today)) is not None:
            problems.append(f"{path}:{line} its exception {reason}")
    problems += [
        f"{path}:{number} its exception excuses nothing" for number in markers if number not in used
    ]
    return problems


def _markers_in(source: str) -> tuple[dict[int, _Marker], list[int]]:
    """The marker on each line, and the lines of comments that name one but can't be read.

    Only comments are read, so a string that looks like a marker isn't one.
    """
    markers: dict[int, _Marker] = {}
    malformed: list[int] = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT or MARKER not in token.string:
            continue
        found = _PARTS.match(token.string)
        if found is None:
            malformed.append(token.start[0])
        else:
            markers[token.start[0]] = _marker(found)
    return markers, malformed


def _marker(found: re.Match[str]) -> _Marker:
    approval = _APPROVAL.match(found["approval"] or "")
    return _Marker(
        found["reason"],
        _date(found["expires"]),
        bool(found["approval"]),
        _date(approval["on"]) if approval else None,
    )


def _marker_line(markers: dict[int, _Marker], lines: list[str], line: int) -> int | None:
    """The line of the marker that covers `line`: on it, or alone on the line above."""
    if line in markers:
        return line
    above = line - 1
    if above in markers and lines[above - 1].lstrip().startswith("#"):
        return above
    return None


def _branches(tree: ast.AST) -> Iterator[int]:
    """The line of each use of an exception's text in a branch."""
    yield from _scan(tree, frozenset(), frozenset())


def _scan(node: ast.AST, names: frozenset[str], texts: frozenset[str]) -> Iterator[int]:
    """Walk `node`. `names` are the exceptions in view, and `texts` the names of their text."""
    if (line := _branch_line(node, names, texts)) is not None:
        yield line
    for children, inner_names, inner_texts in _inner_views(node, names, texts):
        for child in children:
            yield from _scan(child, inner_names, inner_texts)


def _inner_views(
    node: ast.AST, names: frozenset[str], texts: frozenset[str]
) -> Iterator[tuple[Iterable[ast.AST], frozenset[str], frozenset[str]]]:
    """What a node's parts see: the names in view, less any the node binds again, plus its own."""
    if isinstance(node, ast.ExceptHandler):
        if node.name:
            names, texts = names | {node.name}, texts - {node.name}
        yield node.body, names, _with_aliases(node.body, names, texts)
    elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        args = node.args
        every = (*args.posonlyargs, *args.args, args.vararg, *args.kwonlyargs, args.kwarg)
        params = [arg for arg in every if arg is not None]
        bound = {arg.arg for arg in params} | _bound_in(node.body)
        typed = {arg.arg for arg in params if arg.annotation and _is_an_exception(arg.annotation)}
        inner = (names - bound) | typed
        yield node.body, inner, _with_aliases(node.body, inner, texts - bound)
    elif isinstance(node, ast.Lambda):
        bound = {arg.arg for arg in ast.walk(node.args) if isinstance(arg, ast.arg)}
        yield [node.body], names - bound, texts - bound
    elif isinstance(node, ast.ClassDef):
        bound = _bound_in(node.body)
        inner = names - bound
        yield node.body, inner, _with_aliases(node.body, inner, texts - bound)
    elif isinstance(node, _COMPREHENSIONS):
        bound = {
            t.id for g in node.generators for t in ast.walk(g.target) if isinstance(t, ast.Name)
        }
        yield ast.iter_child_nodes(node), names - bound, texts - bound
    elif isinstance(node, ast.Module):
        yield node.body, names, _with_aliases(node.body, names, texts)
    else:
        yield ast.iter_child_nodes(node), names, texts


def _own(nodes: Iterable[ast.AST]) -> Iterator[ast.AST]:
    """The nodes of a body that are in its own scope: not those of a nested function or class."""
    stack = list(nodes)
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, _NEW_SCOPES):
            stack.extend(ast.iter_child_nodes(node))


def _bound_in(body: list[ast.stmt]) -> set[str]:
    bound = set()
    for node in _own(body):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            bound.add(node.id)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            bound.add(node.name)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
    return bound


def _is_an_exception(annotation: ast.expr) -> bool:
    name = (
        annotation.attr if isinstance(annotation, ast.Attribute) else getattr(annotation, "id", "")
    )
    return name in {"Exception", "BaseException"} or name.endswith("Error")


def _with_aliases(
    body: list[ast.stmt], names: frozenset[str], texts: frozenset[str]
) -> frozenset[str]:
    """The names in view that hold text, with those a body assigns it to."""
    found = set(texts)
    grown = True
    while grown:
        grown = False
        for node in _own(body):
            if isinstance(node, ast.Assign) and _is_text(node.value, names, found):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id not in found:
                        found.add(target.id)
                        grown = True
    return frozenset(found)


def _is_text(node: ast.AST, names: frozenset[str], texts: Iterable[str]) -> bool:
    match node:
        case ast.Name(id=name):
            return name in texts
        case ast.Call(func=ast.Name(id="str" | "repr"), args=[ast.Name(id=name)]):
            return name in names
        case ast.Attribute(value=ast.Name(id=name), attr="message" | "args"):
            return name in names
        case ast.Subscript(value=inner):
            return _is_text(inner, names, texts)
        case ast.Call(func=ast.Attribute(value=inner)):
            return _is_text(inner, names, texts)
    return False


def _is_not_text(node: ast.AST) -> bool:
    """A constant that isn't text, or a collection of them."""
    match node:
        case ast.Constant(value=value):
            return not isinstance(value, str | bytes)
        case ast.Tuple(elts=parts) | ast.List(elts=parts) | ast.Set(elts=parts):
            return all(_is_not_text(part) for part in parts)
    return False


def _branch_line(node: ast.AST, names: frozenset[str], texts: frozenset[str]) -> int | None:
    """The line of the node if it branches on an exception's text."""
    if not names and not texts:
        return None
    match node:
        case ast.Compare():
            parts = [
                (part, _is_text(part, names, texts)) for part in (node.left, *node.comparators)
            ]
            # Text beside only numbers, `None`, and the like is a count or a code, not a branch.
            if any(isinstance(op, _COMPARES) for op in node.ops) and any(
                is_text and not all(_is_not_text(other) for other, _ in parts if other is not part)
                for part, is_text in parts
            ):
                return node.lineno
        case ast.Match() if _is_text(node.subject, names, texts):
            return node.lineno
        case ast.Call() if _is_a_text_call(node, names, texts):
            return node.lineno
    return None


def _is_a_text_call(call: ast.Call, names: frozenset[str], texts: frozenset[str]) -> bool:
    arguments = (*call.args, *(keyword.value for keyword in call.keywords))
    match call.func:
        case ast.Attribute(attr=method, value=owner):
            if method in _TEXT_METHODS:
                return _is_text(owner, names, texts)
            if method in _PATTERN_METHODS or (isinstance(owner, ast.Name) and owner.id == "re"):
                return any(_is_text(arg, names, texts) for arg in arguments)
    return False
