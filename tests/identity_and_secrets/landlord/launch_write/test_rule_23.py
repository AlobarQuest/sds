"""Rule 23, the write ask's part: the landlord credential goes only where it's used.

The credential goes only into the Authorization header, never the URL or the body. An ask whose
launch, any path, or any file's content holds it sends nothing and never repeats it. It never shows
in an answer, a reason, or a `repr`, including when the landlord echoes it. An answer's `repr`
never shows a file's content.
"""

import pytest

from sds.identity_and_secrets.landlord_launch import ENDED_STATUS
from sds.identity_and_secrets.landlord_launch_run import RUNNING_STATUS
from sds.identity_and_secrets.landlord_launch_write import (
    PATH_REFUSED_STATUS,
    WRITTEN_STATUS,
    Write,
)
from sds.identity_and_secrets.landlord_replies import REFUSED_KEY, REFUSED_STATUS
from sds.identity_and_secrets.placed_file import CredentialAnswer
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from sds.modules.github.branch_writer import Removed, Written
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, reply
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH
from tests.identity_and_secrets.landlord.launch_write.conftest import (
    EVERY_KIND,
    STEP,
    WRITTEN,
    written_body,
)
from tests.identity_and_secrets.landlord.test_rule_30 import not_of_the_shape

# Made up, distinctive, and only ever a file's content, so a test can show no `repr` holds it.
CONTENT = "-".join(("made", "up", "file", "content", "w5"))
HOLDING = {
    "a path": (Written(f"src/{CREDENTIAL}.py", b"x", "100644"),),
    "a removed path": (Removed(f"{CREDENTIAL}/a"),),
    "a file's content": (Written("a.txt", CREDENTIAL.encode(), "100644"),),
    "an executable's content, mid-file": (
        Written("bin/run", f"#!/bin/sh\necho {CREDENTIAL}\n".encode(), "100755"),
    ),
    "the last of several files": (*EVERY_KIND, Written("z.txt", CREDENTIAL.encode(), "100644")),
}
ECHOES = [
    (WRITTEN_STATUS, written_body(launch=CREDENTIAL)),
    (WRITTEN_STATUS, written_body(detail=CREDENTIAL)),
    (WRITTEN_STATUS, written_body([{"path": CREDENTIAL, "blob": CREDENTIAL}])),
    (RUNNING_STATUS, {"launch": LAUNCH, "step": CREDENTIAL}),
    (PATH_REFUSED_STATUS, {"launch": LAUNCH, "step": STEP, "path": CREDENTIAL}),
    (ENDED_STATUS, {"launch": CREDENTIAL}),
    (REFUSED_STATUS, {REFUSED_KEY: CREDENTIAL}),
    (401, {"error": f"unknown credential {CREDENTIAL}"}),
    (500, f"Traceback: {CREDENTIAL}".encode()),
]


def _shows_none(*texts: str) -> None:
    for text in texts:
        assert CREDENTIAL not in text


@pytest.mark.usefixtures("launched")
def test_rule_23_the_credential_goes_only_in_the_authorization_header(write, landlord):
    write()
    for sent in landlord.sent:
        assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"
        others = [value for name, value in sent.headers.items() if name != "Authorization"]
        assert all(CREDENTIAL not in text for text in (sent.url, *others))
        assert CREDENTIAL.encode() not in (sent.body or b"")


@pytest.mark.parametrize("files", HOLDING.values(), ids=HOLDING.keys())
def test_rule_23_an_ask_whose_files_hold_the_credential_is_couldnt_check_with_nothing_sent(
    write, landlord, files
):
    answer = write(files=files)
    assert answer.answer is Write.COULDNT_CHECK
    assert landlord.sent == []
    _shows_none(repr(answer), str(answer), answer.reason)


def test_rule_23_a_launch_that_holds_the_credential_is_refused_with_nothing_sent(write, landlord):
    # The credential's shape always holds an underscore, which no launch's name does, so such a
    # launch is never a name: it's refused before the credential is read.
    answer = write(launch=CREDENTIAL)
    assert answer.answer is Write.REFUSED
    assert landlord.sent == []
    _shows_none(repr(answer), answer.reason)


@pytest.mark.parametrize(("status", "body"), ECHOES)
def test_rule_23_a_reply_that_echoes_the_credential_shows_none(write, landlord, status, body):
    landlord.answer(reply(status, body))
    answer = write()
    assert answer.answer is Write.COULDNT_CHECK
    _shows_none(repr(answer), str(answer), answer.reason)


@pytest.mark.parametrize("value", list(not_of_the_shape()))
def test_rule_23_a_placed_credential_not_of_its_shape_isnt_in_the_reason(write, placed, value):
    held = not_of_the_shape()[value]
    placed.answer = CredentialAnswer(Read.THE_VALUE, SecretValue(held))
    answer = write()
    for text in (repr(answer), str(answer), answer.reason):
        assert held.strip() not in text


@pytest.mark.usefixtures("launched")
def test_rule_23_no_answers_repr_shows_a_files_content(write, landlord):
    files = (*EVERY_KIND, Written("notes.txt", CONTENT.encode(), "100644"))
    for answer in (write(files=files), write(step=2, files=files)):
        assert CONTENT not in repr(answer)
        assert WRITTEN.content.decode() not in repr(answer)
    landlord.refused_paths = {"notes.txt"}
    refused = write(step=3, files=files)
    assert refused.answer is Write.PATH_REFUSED
    assert CONTENT not in repr(refused)


def test_rule_23_the_caller_and_its_answers_show_no_credential(caller, write):
    for answer in (write(), write()):
        _shows_none(repr(answer), str(answer))
    _shows_none(repr(caller), str(caller))
