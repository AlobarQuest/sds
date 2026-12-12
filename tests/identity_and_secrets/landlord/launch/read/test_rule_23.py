"""Rule 23, the read-out ask's part: the landlord credential goes only where it's used.

The credential goes only into the Authorization header, never the URL or the body. A read whose
launch name holds it is never sent. It never shows in an answer, a reason, or a `repr`, including
when the landlord puts it in a path or in a file's content: such a read is couldn't check. An
answer's `repr` never shows a file's content.
"""

import pytest

from sds.identity_and_secrets.landlord_launch import ENDED_STATUS
from sds.identity_and_secrets.landlord_launch_read import READ_STATUS, ReadAnswer, ReadOut
from sds.identity_and_secrets.landlord_launch_run import RUNNING_STATUS
from sds.identity_and_secrets.landlord_replies import REFUSED_KEY, REFUSED_STATUS
from sds.identity_and_secrets.values import SecretValue
from sds.modules.github.branch_writer import Removed, Written
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, reply
from tests.identity_and_secrets.landlord.launch.read.conftest import (
    EVERY_KIND,
    WRITTEN,
    gone,
    held,
    read_body,
)

# Made up, distinctive, and only ever a file's content, so a test can show no `repr` holds it.
CONTENT = "-".join(("made", "up", "file", "content", "q4"))
ECHOES = {
    "a path": read_body([held(f"src/{CREDENTIAL}.py", b"x")]),
    "a removed path": read_body([gone(f"{CREDENTIAL}/a")]),
    "a symlink's path": read_body([held(f"{CREDENTIAL}", b"x", "120000")]),
    "a file's content": read_body([held(*WRITTEN[:1], CREDENTIAL.encode())]),
    "an executable's content, mid-file": read_body(
        [held("bin/run", f"#!/bin/sh\necho {CREDENTIAL}\n".encode(), "100755")]
    ),
    "the launch": read_body(launch=CREDENTIAL),
    "another key": read_body(detail=CREDENTIAL),
    "a mode": read_body([held("a", b"x") | {"mode": CREDENTIAL}]),
    "content that isn't base64": read_body([held("a", b"x") | {"content": CREDENTIAL}]),
    "the whole body": CREDENTIAL.encode(),
}
OTHER_ECHOES = [
    (RUNNING_STATUS, {"launch": CREDENTIAL}),
    (ENDED_STATUS, {"launch": CREDENTIAL}),
    (REFUSED_STATUS, {REFUSED_KEY: CREDENTIAL}),
    (401, {"error": f"unknown credential {CREDENTIAL}"}),
    (500, f"Traceback: {CREDENTIAL}".encode()),
]


def _shows_none(*texts: str) -> None:
    for text in texts:
        assert CREDENTIAL not in text


pytestmark = pytest.mark.usefixtures("started")


def test_rule_23_the_credential_goes_only_in_the_authorization_header(read, landlord):
    read()
    for sent in landlord.sent:
        assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"
        others = [value for name, value in sent.headers.items() if name != "Authorization"]
        assert all(CREDENTIAL not in text for text in (sent.url, *others))
        assert CREDENTIAL.encode() not in (sent.body or b"")


@pytest.mark.parametrize("body", ECHOES.values(), ids=ECHOES.keys())
def test_rule_23_a_read_that_holds_the_credential_is_couldnt_check_and_shows_none(
    read, landlord, body
):
    landlord.answer(reply(READ_STATUS, body))
    answer = read()
    assert answer.answer is ReadOut.COULDNT_CHECK
    assert (answer.files, answer.unwritable) == (None, None)
    _shows_none(repr(answer), str(answer), answer.reason)


@pytest.mark.parametrize(("status", "body"), OTHER_ECHOES)
def test_rule_23_another_reply_that_echoes_the_credential_shows_none(read, landlord, status, body):
    landlord.answer(reply(status, body))
    answer = read()
    assert answer.answer is ReadOut.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)


def test_rule_23_a_launch_name_that_holds_the_credential_is_never_sent(read, landlord, placed):
    placed.answer = type(placed.answer)(placed.answer.answer, SecretValue("launch-1"))
    sent = len(landlord.sent)
    answer = read("launch-1")
    assert answer.answer is ReadOut.COULDNT_CHECK
    assert "launch-1" not in answer.reason
    assert len(landlord.sent) == sent


def test_rule_23_an_answers_repr_shows_paths_and_counts_never_content(read, landlord):
    landlord.files = [*EVERY_KIND, held("notes.txt", CONTENT.encode())]
    answer = read()
    assert answer.answer is ReadOut.READ
    shown = repr(answer)
    assert CONTENT not in shown
    for kind in EVERY_KIND:
        assert str(kind["path"]) in shown
    assert all(
        change.content.decode() not in shown
        for change in answer.files
        if isinstance(change, Written) and change.content
    )


def test_rule_23_a_built_answers_repr_shows_no_content():
    answer = ReadAnswer(
        ReadOut.READ,
        files=(Written("a.txt", CONTENT.encode(), "100644"), Removed("b.txt")),
        unwritable=(),
    )
    assert CONTENT not in repr(answer)
    assert CONTENT not in str(answer)
    assert "a.txt" in repr(answer)
    assert "b.txt" in repr(answer)


def test_rule_23_the_caller_and_its_answers_show_no_credential(caller, read):
    for answer in (read(), read()):
        _shows_none(repr(answer), str(answer))
    _shows_none(repr(caller), str(caller))
