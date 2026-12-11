"""The compact JSON text has one home: the two fingerprinted encodings are written through
`compact_text`, and no other file keeps its own copy of the compact form (build quality 1)."""

import ast
from pathlib import Path

import sds
from sds.checks import json_text
from sds.make import candidate
from sds.propose import proposal_version
from sds.record.samples import VERSION

SRC = Path(sds.__file__).parent
HOME = Path("checks/json_text.py")
# A length count of a list, not a mapping: `compact_text` takes a mapping.
LIST_LENGTH = Path("propose/size_limit.py")
COMPACT = (",", ":")


def _compact_dumps_in(path: Path) -> int:
    tree = ast.parse(path.read_text())
    return sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        for keyword in node.keywords
        if keyword.arg == "separators"
        and isinstance(keyword.value, ast.Tuple)
        and tuple(getattr(item, "value", None) for item in keyword.value.elts) == COMPACT
    )


def _spy(monkeypatch, module):
    bodies = []

    def spy(body):
        bodies.append(body)
        return json_text.compact_text(body)

    monkeypatch.setattr(module, "compact_text", spy)
    return bodies


def test_a_proposal_version_s_encoding_is_written_by_the_home(monkeypatch):
    bodies = _spy(monkeypatch, proposal_version)
    assert VERSION.encoding() == json_text.compact_text(VERSION.content())
    assert bodies == [VERSION.content()]


def test_a_candidate_s_encoding_is_written_by_the_home(monkeypatch):
    made = candidate.Candidate(commit="c" * 40, base="b" * 40)
    bodies = _spy(monkeypatch, candidate)
    assert made.encoding() == json_text.compact_text(made.content())
    assert bodies == [made.content()]


def test_only_the_home_and_the_list_length_write_the_compact_form():
    found = {
        path.relative_to(SRC): count
        for path in sorted(SRC.rglob("*.py"))
        if (count := _compact_dumps_in(path))
    }
    assert found == {HOME: 1, LIST_LENGTH: 1}
