"""The record keeps a proposal version in a `Proposed` entry, under its number, and changes none.

Its fingerprint isn't kept: it's recomputed from the content the entry's body holds.
"""

from dataclasses import replace

import pytest

from sds.identity_and_secrets.values import fingerprint_of
from sds.orchestrator.entries import ConflictError, Proposed
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import encoding_of, fingerprint
from sds.record.errors import UnreadableEntryError
from sds.record.rows import entry_of, row_of
from sds.record.samples import (
    CLIENT,
    INSTANCE,
    MODEL,
    MODULE,
    NOON,
    VERSION,
    VERSION_2,
    VERSION_WITH_A_DEPENDENCY,
    VERSION_WITH_A_KIND,
    VERSION_WITH_AN_ADVISORY,
    WARDEN,
)
from tests.orchestrator.conftest import InMemoryRecord


def _proposed(work, number=1, version=VERSION, by=MODEL, **changed):
    values = {"work": work, "stage": Stage.PROPOSE, "round": 1, "by": by, "at": NOON}
    return Proposed(**(values | changed), number=number, version=version)


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")


def test_its_fingerprint_is_recomputed_from_the_body_the_record_keeps(database, record, work):
    record.add(_proposed(work))
    [(name, body)] = database.rows(work, "name, body")
    assert name == "1"
    assert "fingerprint" not in body and "number" not in body
    assert fingerprint_of(encoding_of(body)) == fingerprint(VERSION)
    [read] = record.entries(work)
    assert fingerprint(read.version) == fingerprint(VERSION)


@pytest.mark.parametrize(("by", "version"), [(MODEL, VERSION), (MODULE, VERSION_WITH_A_KIND)])
def test_a_version_with_a_kind_and_one_with_none_each_come_back_as_kept(either, work, by, version):
    entry = _proposed(work, by=by, version=version)
    either.add(entry)
    [read] = either.entries(work)
    assert read == entry
    assert read.version.kind == version.kind
    assert fingerprint(read.version) == fingerprint(version)


def test_a_kind_changes_the_fingerprint():
    assert VERSION_WITH_A_KIND.kind is not None
    assert replace(VERSION_WITH_A_KIND, kind=None) == VERSION_2
    assert fingerprint(VERSION_WITH_A_KIND) != fingerprint(VERSION_2)


def test_its_name_is_its_number_as_text(work):
    assert _proposed(work, 12).name == "12"
    assert _proposed(work, 1).key != _proposed(work, 2).key


def test_a_new_version_is_a_new_entry_under_the_next_number(either, work):
    first, second = _proposed(work), _proposed(work, 2, VERSION_2)
    either.add(first)
    either.add(second)
    assert list(either.entries(work)) == [first, second]


def test_the_same_entry_again_adds_nothing(either, work):
    entry = _proposed(work)
    either.add(entry)
    either.add(replace(entry, at=entry.at.replace(hour=13)))
    assert list(either.entries(work)) == [entry]


@pytest.mark.parametrize("by", [MODEL, WARDEN])
def test_different_content_or_writer_under_the_same_number_is_a_conflict(either, work, by):
    entry = _proposed(work)
    either.add(entry)
    other = _proposed(work, version=VERSION_2) if by is MODEL else _proposed(work, by=by)
    with pytest.raises(ConflictError):
        either.add(other)
    assert list(either.entries(work)) == [entry]


WRITERS = [(MODEL, VERSION), (WARDEN, VERSION), (MODULE, VERSION_WITH_A_KIND)]


@pytest.mark.parametrize(("by", "version"), WRITERS)
def test_a_model_the_warden_or_a_module_writes_it(work, by, version):
    assert _proposed(work, by=by, version=version).by == by


@pytest.mark.parametrize("by", [CLIENT, INSTANCE])
def test_no_one_else_writes_it(work, by):
    with pytest.raises(ValueError, match="can't be by"):
        _proposed(work, by=by)


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.PROPOSE])
def test_it_is_at_propose(work, stage):
    with pytest.raises(ValueError, match="at Propose"):
        _proposed(work, stage=stage)


@pytest.mark.parametrize("number", [0, -1, "1", 1.0, True, None])
def test_its_number_is_a_whole_number_from_1(work, number):
    with pytest.raises(ValueError, match="number"):
        _proposed(work, number)


@pytest.mark.parametrize("version", [None, VERSION.content(), VERSION.may_touch])
def test_it_holds_a_proposal_version(work, version):
    with pytest.raises(ValueError, match="holds a proposal version"):
        _proposed(work, version=version)


@pytest.mark.parametrize("name", ["01", "1_0", " 1", "x"])
def test_a_row_whose_name_isnt_its_number_written_plainly_cant_be_read(work, name):
    row = row_of(_proposed(work)) | {"name": name, "number": 1}
    with pytest.raises(UnreadableEntryError):
        entry_of(row)


def test_a_row_with_a_kind_that_isnt_declared_cant_be_read_and_isnt_repeated(work):
    row = row_of(_proposed(work))
    body = VERSION.content() | {"may_touch": [["a secret-ish kind", "app"]]}
    with pytest.raises(UnreadableEntryError) as refused:
        entry_of(row | {"body": body, "number": 1})
    assert "secret-ish" not in str(refused.value)


WITH_A_KIND = VERSION_WITH_A_KIND.content()
NOT_ADDED = "its kind isn't what was added"


@pytest.mark.parametrize(
    ("body", "why"),
    [
        ({name: value for name, value in WITH_A_KIND.items() if name != "kind"}, "no kind"),
        (WITH_A_KIND | {"kind": 7}, NOT_ADDED),
        (WITH_A_KIND | {"kind": ["secret-ish"]}, NOT_ADDED),
        (WITH_A_KIND | {"kind": {"secret-ish": 1}}, NOT_ADDED),
        (WITH_A_KIND | {"kind": " "}, "can't be read: ValueError"),
    ],
)
def test_a_row_whose_kind_cant_be_read_names_why_and_doesnt_repeat_it(work, body, why):
    row = row_of(_proposed(work, by=MODULE, version=VERSION_WITH_A_KIND))
    with pytest.raises(UnreadableEntryError, match=why) as refused:
        entry_of(row | {"body": body, "number": 1})
    assert "secret-ish" not in str(refused.value)


NOT_AN_ENTRY = "what it may touch has an entry that isn't a kind and an item, as two texts"
A_FOLDER = "what it may touch has an entry that names a folder"


@pytest.mark.parametrize(
    ("entry", "why"),
    [
        ("secret-ish", NOT_AN_ENTRY),
        (["a database"], NOT_AN_ENTRY),
        (["a database", "secret-ish", "x"], NOT_AN_ENTRY),
        (["a database", 7], NOT_AN_ENTRY),
        (["a secret-ish kind", "app"], "what it may touch has a kind that isn't declared"),
        (["a file path in the member", "secret-ish/"], A_FOLDER),
    ],
)
def test_a_row_whose_list_entry_cant_be_read_names_why_and_doesnt_repeat_it(work, entry, why):
    row = row_of(_proposed(work))
    body = VERSION.content() | {"may_touch": [entry]}
    with pytest.raises(UnreadableEntryError) as refused:
        entry_of(row | {"body": body, "number": 1})
    assert str(refused.value).endswith(f"can't be read: {why}")
    assert "secret-ish" not in str(refused.value)


def test_a_version_with_a_dependency_comes_back_as_kept(either, work):
    entry = _proposed(work, by=MODULE, version=VERSION_WITH_A_DEPENDENCY)
    either.add(entry)
    [read] = either.entries(work)
    assert read == entry
    assert read.version.dependency == VERSION_WITH_A_DEPENDENCY.dependency
    assert fingerprint(read.version) == fingerprint(VERSION_WITH_A_DEPENDENCY)


def test_a_dependency_s_body_on_postgresql_gives_the_same_fingerprint(database, record, work):
    record.add(_proposed(work, by=MODULE, version=VERSION_WITH_A_DEPENDENCY))
    [(_, body)] = database.rows(work, "name, body")
    assert fingerprint_of(encoding_of(body)) == fingerprint(VERSION_WITH_A_DEPENDENCY)


def test_a_version_with_no_dependency_comes_back_with_none(either, work):
    entry = _proposed(work)
    either.add(entry)
    [read] = either.entries(work)
    assert read.version.dependency is None


WITH_A_DEPENDENCY = VERSION_WITH_A_DEPENDENCY.content()
HELD = {"name": "dep-zq31", "old": "7.31.4-zq", "new": "8.0.0-zq"}


def _with(dependency):
    return WITH_A_DEPENDENCY | {"dependency": dependency}


@pytest.mark.parametrize(
    "body",
    [
        {name: value for name, value in WITH_A_DEPENDENCY.items() if name != "dependency"},
        _with("dep-zq31"),
        _with(["dep-zq31", "7.31.4-zq", "8.0.0-zq"]),
        _with(7),
        _with({}),
        _with({"name": "dep-zq31", "old": "7.31.4-zq"}),
        _with(HELD | {"pinned": "dep-zq31"}),
        _with({"name": "dep-zq31", "old": "7.31.4-zq", "newer": "8.0.0-zq"}),
        _with(HELD | {"name": 7}),
        _with(HELD | {"name": " "}),
        _with(HELD | {"old": "v7.31.4-zq"}),
        _with(HELD | {"new": "^8.0.0-zq"}),
        _with(HELD | {"new": None}),
    ],
    ids=[
        "missing",
        "text",
        "a list",
        "a number",
        "an empty object",
        "a key less",
        "a key more",
        "another key",
        "a name that isn't text",
        "a blank name",
        "an old version refused",
        "a new version refused",
        "a new version that's null",
    ],
)
def test_a_row_whose_dependency_cant_be_read_isnt_read_and_isnt_repeated(work, body):
    row = row_of(_proposed(work, by=MODULE, version=VERSION_WITH_A_DEPENDENCY))
    with pytest.raises(UnreadableEntryError) as refused:
        entry_of(row | {"body": body, "number": 1})
    message = str(refused.value)
    assert "dependency" in message
    for value in ("dep-zq31", "zq", "7.31.4", "8.0.0", "pinned", "newer"):
        assert value not in message


def test_a_version_with_an_advisory_comes_back_as_kept(either, work):
    entry = _proposed(work, by=MODULE, version=VERSION_WITH_AN_ADVISORY)
    either.add(entry)
    [read] = either.entries(work)
    assert read == entry
    assert fingerprint(read.version) == fingerprint(VERSION_WITH_AN_ADVISORY)


ADVISED = {"ids": ["zq-41", "zq-42"], "vulnerable": "<8.0.0-zq"}


@pytest.mark.parametrize(
    "advisory",
    [
        "zq-41",
        {"ids": ["zq-41"]},
        ADVISED | {"pinned": "zq-41"},
        ADVISED | {"ids": "zq-41"},
        ADVISED | {"ids": []},
        ADVISED | {"ids": ["zq-41", "zq-41"]},
        ADVISED | {"vulnerable": "^8.0.0-zq"},
    ],
    ids=["text", "a key less", "a key more", "ids as text", "no ids", "an id twice", "a range"],
)
def test_a_row_whose_advisory_cant_be_read_isnt_read_and_isnt_repeated(work, advisory):
    row = row_of(_proposed(work, by=MODULE, version=VERSION_WITH_AN_ADVISORY))
    body = VERSION_WITH_AN_ADVISORY.content() | {"advisory": advisory}
    with pytest.raises(UnreadableEntryError) as refused:
        entry_of(row | {"body": body, "number": 1})
    message = str(refused.value)
    assert "advisory" in message
    for value in ("zq", "8.0.0", "pinned"):
        assert value not in message
