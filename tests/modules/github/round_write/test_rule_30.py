"""Rule 30, the round's write's call: a reply is GitHub's word through the module, so it's read
strictly. Any other shape, an answer's extra or missing key (the ask's message among them), and a
reply about another work, round, launch, base, or branch are refused with `CouldntCheck`, in fixed
words that never repeat the reply."""

import json

import pytest

from sds.modules.github.answers import CouldntCheck
from sds.modules.github.branch_answers import Why
from sds.modules.github.round_write_call import read_reply
from tests.modules.github.round_write.conftest import ASKED, reply_body

MARKER = "zz-round-write-marker-q7"
FILE = {"path": "src/hello.txt", "mode": "100644", "blob": "c" * 40}
GONE = "gone"
REFUSED = "refused: TAKEN"
GITHUBS = "refused: GITHUB, with GitHub's reason"


def _with_file(**changed):
    return reply_body(files=[FILE | changed])


MALFORMED = {
    "not JSON": f"not JSON {MARKER}",
    "a list": [MARKER],
    "an unknown key": reply_body(more=MARKER),
    "a reason": reply_body(GONE, reason=MARKER),
    "content": reply_body(content=MARKER),
    "no answer": reply_body(answer=None),
    "an unknown answer": reply_body(answer=MARKER),
    "an answer by its name": reply_body(answer="WRITTEN"),
    "an answer that isn't text": reply_body(answer=True),
    "written with no commit": reply_body(commit=None),
    "written with no branch": reply_body(branch=None),
    "written with no files": reply_body(files=None),
    "gone with a commit": reply_body(GONE, commit="c" * 40),
    "gone with files": reply_body(GONE, files=[FILE]),
    "unwritable with no paths": reply_body("unwritable", unwritable=None),
    "refused with no case": reply_body(REFUSED, why=None),
    "refused with an unknown case": reply_body(REFUSED, why=MARKER),
    "refused with a case by its name": reply_body(REFUSED, why=Why.TAKEN.name),
    "GitHub's reason on a taken branch": reply_body(REFUSED, githubs_reason="Reference exists"),
    "GitHub's reason on the landlord's refusal": reply_body(
        "refused: NOT_ON_THE_LIST", githubs_reason="Reference exists"
    ),
    "GitHub's reason on two lines": reply_body(GITHUBS, githubs_reason="one\ntwo"),
    "GitHub's reason too long": reply_body(GITHUBS, githubs_reason="x" * 201),
    "a reason on couldn't check": reply_body("couldn't check", reason=MARKER),
    "another work": reply_body(work=f"another work {MARKER}"),
    "another round": reply_body(round=2),
    "a round as text": reply_body(round="1"),
    "a round that's true": reply_body(round=True),
    "another launch": reply_body(launch="client-a-round-2"),
    "another base": reply_body(base="d" * 40),
    "a message": reply_body(message=MARKER),
    "the ask's message": reply_body(message=ASKED.message),
    "another branch": reply_body(branch=f"sds/{MARKER}/round-1"),
    "a commit in capitals": reply_body(commit="C" * 40),
    "a short commit": reply_body(commit="c" * 39),
    "the commit is the base": reply_body(commit=ASKED.base),
    "files that aren't a list": reply_body(files={"path": MARKER}),
    "an empty list of files": reply_body(files=[]),
    "a file that isn't an object": reply_body(files=[MARKER]),
    "a blob id in capitals": _with_file(blob="C" * 40),
    "a short blob id": _with_file(blob="c" * 39),
    "a blob id that isn't text": _with_file(blob=12),
    "a symlink's mode": _with_file(mode="120000"),
    "a mode that isn't text": _with_file(mode=["100644"]),
    "a file with content": _with_file(content=MARKER),
    "a file with no blob id": reply_body(files=[{"path": "a", "mode": "100644"}]),
    "removed as false": reply_body(files=[{"path": "a", "removed": False}]),
    "removed with a mode": reply_body(files=[{"path": "a", "removed": True, "mode": "100644"}]),
    "an absolute path": _with_file(path=f"/{MARKER}"),
    "a path with a dot-dot": _with_file(path=f"../{MARKER}"),
    "a path in .git": _with_file(path=".git/config"),
    "a path that isn't text": _with_file(path=7),
    "unsorted paths": reply_body(files=[FILE | {"path": "b"}, FILE | {"path": "a"}]),
    "a path twice": reply_body(files=[FILE | {"path": "a"}, {"path": "a", "removed": True}]),
    "unwritable unsorted": reply_body(
        "unwritable",
        unwritable=[{"path": "b", "kind": "a symlink"}, {"path": "a", "kind": "a symlink"}],
    ),
    "unwritable twice": reply_body(
        "unwritable", unwritable=[{"path": "a", "kind": "a symlink"}] * 2
    ),
    "unwritable of an unknown kind": reply_body(
        "unwritable", unwritable=[{"path": "a", "kind": MARKER}]
    ),
    "unwritable with a target": reply_body(
        "unwritable", unwritable=[{"path": "a", "kind": "a symlink", "target": MARKER}]
    ),
    "unwritable empty": reply_body("unwritable", unwritable=[]),
}


@pytest.mark.parametrize("name", list(MALFORMED))
def test_rule_30_a_reply_of_any_other_shape_is_couldnt_check_in_fixed_words(name):
    given = MALFORMED[name]
    text = given if isinstance(given, str) else json.dumps(given)
    with pytest.raises(CouldntCheck) as refused:
        read_reply(text, ASKED)
    assert MARKER not in str(refused.value)


def test_rule_30_a_reply_that_isnt_text_is_couldnt_check():
    with pytest.raises(CouldntCheck):
        read_reply(json.dumps(reply_body()).encode(), ASKED)


def test_rule_30_a_reply_with_a_key_named_twice_is_couldnt_check():
    text = json.dumps(reply_body(GONE))[:-1] + ',"answer":"gone"}'
    with pytest.raises(CouldntCheck):
        read_reply(text, ASKED)
