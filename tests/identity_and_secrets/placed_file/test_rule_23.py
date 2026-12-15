"""Rule 23, the placed file's part: the credential goes from where it's placed to what uses it.

`PlacedFile` keeps nothing but the path: after a read, no attribute holds the value. No reason it
gives holds the value, the file's content, or the path, since a path can say where the credential
is.
"""

import os

from sds.identity_and_secrets.landlord_replies import read_credential
from sds.identity_and_secrets.placed_file import LARGEST_FILE, PlacedFile
from sds.identity_and_secrets.store import Read
from tests.identity_and_secrets.placed_file.conftest import MARKED_DIRECTORY, VALUE, Place


def attributes_of(placed: object) -> list[object]:
    """Every attribute `placed` holds, by its slots and its `__dict__`."""
    names = [*getattr(type(placed), "__slots__", ()), *getattr(placed, "__dict__", {})]
    return [getattr(placed, name) for name in names if hasattr(placed, name)]


def test_rule_23_no_attribute_holds_the_value_after_a_read(place: Place):
    path = place()
    placed = PlacedFile(path)
    assert placed.read().answer is Read.THE_VALUE
    assert read_credential(placed) is not None
    assert attributes_of(placed) == [path]
    assert VALUE not in repr(placed)
    assert all(VALUE not in repr(held) for held in attributes_of(placed))


def test_rule_23_the_answer_shows_no_value(place: Place):
    answer = PlacedFile(place()).read()
    assert VALUE not in repr(answer)
    assert VALUE not in str(answer)


def test_rule_23_no_reason_holds_the_value_or_the_path(place: Place, monkeypatch):
    marked = place().parent
    link = marked / "link"
    link.symlink_to(marked / "credential")
    directory = marked / "a-directory"
    directory.mkdir()
    sources = [
        link,
        directory,
        place(mode=0o440, name="group"),
        place(mode=0o600, name="writable"),
        place(content=b"", name="empty"),
        place(content=VALUE * (LARGEST_FILE // len(VALUE) + 1), name="large"),
        place(content=VALUE.encode() + b"\xff", name="not-utf8"),
    ]
    reasons = [PlacedFile(path).read().reason for path in sources]
    another = os.geteuid() + 1
    monkeypatch.setattr(os, "geteuid", lambda: another)
    reasons.append(PlacedFile(place(name="owned")).read().reason)
    assert all(reasons), reasons
    for reason in reasons:
        assert VALUE not in reason
        assert MARKED_DIRECTORY not in reason
        assert str(marked) not in reason
