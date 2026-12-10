"""Check that no code branches on an exception's text.

A message is for a person. Code that reads meaning out of it, by comparing it, matching its start
or end, or running a pattern over it, breaks when the words change. The exception should hold the
meaning in a typed field, and the code should match on that.

For a name that an `except ... as` binds, or a parameter typed as an exception, the check flags
`str(name)`, `name.args[...]`, and `name.message`, and a name assigned from one of them, when
it is used in a comparison (`==`, `!=`, `in`, `not in`), in `.startswith` or `.endswith`, or in a
call of `re`. Passing the text along, into a reason, a log, or a message, isn't flagged.

A line may be excused by a marker on it, or alone on the line above it:

    # text-branch: <reason>; expires <YYYY-MM-DD>; approved by <who> <YYYY-MM-DD>

The marker is the exception, so it moves with its line. It fails on the day after it expires, when
it gives no reason, and when it excuses nothing. A marker is on a line, not in a list of files, so
that an exception can't outlive the code it was given for.
"""

import ast
import io
import re
import tokenize
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.tree import files_in, text_of

FIX = "branches on an exception's text; give the exception a typed field and match on that"
MARKER = "text-branch:"
_PARTS = re.compile(
    rf"#\s*{MARKER}\s*(?P<reason>[^;]*?)\s*"
    r"(?:;\s*expires\s+(?P<expires>[^;]*?)\s*)?"
    r"(?:;\s*approved by\b\s*(?P<approval>.*?)\s*)?$"
)
_TEXT_METHODS = {"startswith", "endswith"}
_COMPARES = (ast.Eq, ast.NotEq, ast.In, ast.NotIn)


@dataclass(frozen=True)
class _Marker:
    reason: str
    expires: date | None
    approved: bool

    def problem(self, today: date) -> str | None:
        if not self.reason:
            return "gives no reason"
        if self.expires is None:
            return "has no expiry date"
        if not self.approved:
            return "isn't approved"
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
        markers = _markers_in(source)
    except (SyntaxError, tokenize.TokenError) as error:
        raise CouldntCheckError(f"{path} can't be read as Python: {error}") from error
    lines = source.splitlines()
    problems = []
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


def _markers_in(source: str) -> dict[int, _Marker]:
    """The marker on each line, read from comments only, so a string that looks like one isn't."""
    markers = {}
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT and MARKER in token.string:
            if (found := _PARTS.match(token.string)) is not None:
                markers[token.start[0]] = _marker(found)
    return markers


def _marker(found: re.Match[str]) -> _Marker:
    try:
        expires = date.fromisoformat(found["expires"] or "")
    except ValueError:
        expires = None
    return _Marker(found["reason"], expires, bool((found["approval"] or "").strip()))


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
    for scope, names in _scopes(tree):
        yield from _uses(scope, _with_aliases(scope, names))


def _scopes(tree: ast.AST) -> Iterator[tuple[ast.AST, set[str]]]:
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.name:
            yield node, {node.name}
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            args = node.args
            typed = {
                arg.arg
                for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs)
                if arg.annotation is not None and _is_an_exception(arg.annotation)
            }
            if typed:
                yield node, typed


def _is_an_exception(annotation: ast.expr) -> bool:
    name = (
        annotation.attr if isinstance(annotation, ast.Attribute) else getattr(annotation, "id", "")
    )
    return name in {"Exception", "BaseException"} or name.endswith("Error")


def _with_aliases(scope: ast.AST, names: set[str]) -> tuple[set[str], set[str]]:
    """The exception's names, and the names that are assigned its text."""
    texts: set[str] = set()
    grown = True
    while grown:
        grown = False
        for node in ast.walk(scope):
            if isinstance(node, ast.Assign) and _is_text(node.value, names, texts):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id not in texts:
                        texts.add(target.id)
                        grown = True
    return names, texts


def _is_text(node: ast.AST, names: set[str], texts: set[str]) -> bool:
    match node:
        case ast.Name(id=name):
            return name in texts
        case ast.Call(func=ast.Name(id="str"), args=[ast.Name(id=name)]):
            return name in names
        case ast.Attribute(value=ast.Name(id=name), attr="message"):
            return name in names
        case ast.Subscript(value=ast.Attribute(value=ast.Name(id=name), attr="args")):
            return name in names
        case ast.Call(func=ast.Attribute(value=inner)):
            return _is_text(inner, names, texts)
    return False


def _uses(scope: ast.AST, aliases: tuple[set[str], set[str]]) -> Iterator[int]:
    names, texts = aliases
    for node in ast.walk(scope):
        if isinstance(node, ast.Compare):
            if any(isinstance(op, _COMPARES) for op in node.ops) and any(
                _is_text(part, names, texts) for part in (node.left, *node.comparators)
            ):
                yield node.lineno
        elif isinstance(node, ast.Call):
            if _is_a_text_call(node, names, texts):
                yield node.lineno


def _is_a_text_call(call: ast.Call, names: set[str], texts: set[str]) -> bool:
    match call.func:
        case ast.Attribute(value=ast.Name(id="re")):
            return any(_is_text(arg, names, texts) for arg in call.args)
        case ast.Attribute(attr=method, value=owner) if method in _TEXT_METHODS:
            return _is_text(owner, names, texts)
    return False
