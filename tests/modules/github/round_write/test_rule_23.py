"""Rule 23, the round's write: no reply's text and no answer's `repr` holds a file's content, a
symlink's target, or a credential, even when the content is shaped like a secret. Each secret-shaped
value is built when the test runs, so no file holds one."""

import base64
import json

import pytest

from sds.checks.secret_shapes import kinds_in
from sds.identity_and_secrets.landlord_launch_read import READ_STATUS, read_answer_from
from sds.modules.github.branch_writer import Written
from sds.modules.github.round_write import RoundWrite
from sds.modules.github.round_write_call import read_reply, reply
from tests.modules.github.branch.conftest import Round
from tests.modules.github.round_write.conftest import ASKED, LAUNCH, blobs, read

# A GitHub token's shape and a private key's header, joined when the test runs.
SHAPED = ("gh" + "p_" + "Q" * 36, "-----BEGIN " + "RSA PRIVATE KEY-----")
LANDLORD = "-".join(("made", "up", "landlord", "credential", "for", "tests"))


def _shown(answer) -> list[str]:
    text = reply(ASKED, answer)
    return [text, repr(answer), repr(read_reply(text, ASKED))]


@pytest.mark.parametrize("shaped", SHAPED)
def test_rule_23_a_written_reply_holds_no_content_even_of_a_secrets_shape(
    write_from, github, made, shaped
):
    content = f"{shaped} {LANDLORD}".encode()
    Round.ready(github)
    github.on(Round.BLOBS, *blobs(content))
    answer, _ = write_from(read(files=(Written("src/key.txt", content, "100644"),)))
    assert answer.answer is RoundWrite.WRITTEN
    for shown in _shown(answer):
        assert shaped not in shown and LANDLORD not in shown and made.TOKEN not in shown
        assert kinds_in(shown) == []


@pytest.mark.parametrize("shaped", SHAPED)
def test_rule_23_an_unwritable_reply_holds_no_symlinks_target(write_from, github, shaped):
    target = base64.b64encode(shaped.encode()).decode()
    files = [{"path": "a/link", "mode": "120000", "content": target}]
    body = json.dumps({"launch": LAUNCH, "files": files}).encode()
    answer, _ = write_from(read_answer_from(READ_STATUS, body, LAUNCH))
    assert answer.answer is RoundWrite.UNWRITABLE
    for shown in _shown(answer):
        assert shaped not in shown and target not in shown
        assert kinds_in(shown) == []


def test_rule_23_the_github_token_in_content_never_reaches_the_answer(write_from, github, made):
    held = Written("a.txt", f"x {made.TOKEN}".encode(), "100644")
    answer, _ = write_from(read(files=(held,)))
    assert answer.answer is RoundWrite.COULDNT_CHECK
    assert github.sent == []
    for shown in _shown(answer) + [answer.reason]:
        assert made.TOKEN not in shown
