"""Rule 23, the deploy ask's part: the landlord credential goes only where it's used.

The credential goes only into the Authorization header. It never shows in an answer, a reason, or
a `repr`, including when the landlord echoes it back. The deploy's call never puts a couldn't
check's reason in its reply, and no reply's text reaches the reason its read gives.
"""

import pytest

from sds.identity_and_secrets.deploy_call import COULDNT_DEPLOY, read_reply
from sds.identity_and_secrets.deploy_call import reply as call_reply
from sds.identity_and_secrets.landlord_deploy import (
    COMMIT_KEY,
    STARTED_STATUS,
    Deploy,
    DeployAnswer,
)
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
)
from sds.identity_and_secrets.placed_file import CredentialAnswer
from sds.identity_and_secrets.store import Read
from tests.identity_and_secrets.landlord.conftest import (
    CREDENTIAL,
    MERGED,
    RESOURCE_NAME,
    reply,
)
from tests.identity_and_secrets.landlord.deploy.conftest import malformed

# Replies that echo the credential back, each in a place a reason could quote.
ECHOES = [
    (STARTED_STATUS, {RESOURCE: CREDENTIAL, COMMIT_KEY: MERGED}),
    (STARTED_STATUS, {RESOURCE: RESOURCE_NAME, COMMIT_KEY: CREDENTIAL}),
    (STARTED_STATUS, {RESOURCE: RESOURCE_NAME, COMMIT_KEY: MERGED, CREDENTIAL: CREDENTIAL}),
    (STARTED_STATUS, CREDENTIAL.encode()),
    (REFUSED_STATUS, {REFUSED_KEY: CREDENTIAL}),
    (401, {"error": f"unknown credential {CREDENTIAL}"}),
    (500, f"Traceback: Bearer {CREDENTIAL}".encode()),
]


def _shows_none(*texts: str) -> None:
    for text in texts:
        assert CREDENTIAL not in text


def test_rule_23_the_credential_goes_only_in_the_authorization_header(deploy, landlord):
    deploy()
    [sent] = landlord.sent
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"
    others = [value for name, value in sent.headers.items() if name != "Authorization"]
    _shows_none(sent.url, *others)
    assert CREDENTIAL.encode() not in (sent.body or b"")


def test_rule_23_a_started_answer_and_the_callers_repr_show_no_credential(caller, deploy):
    answer = deploy()
    assert answer.answer is Deploy.STARTED
    _shows_none(repr(answer), str(answer), repr(caller), str(caller))


@pytest.mark.parametrize(("status", "body"), ECHOES)
def test_rule_23_a_reply_that_echoes_the_credential_shows_none_of_it(
    deploy, landlord, status, body
):
    landlord.answer(reply(status, body))
    answer = deploy()
    assert answer.answer is Deploy.COULDNT_CHECK
    _shows_none(repr(answer), str(answer), answer.reason)


def test_rule_23_a_credential_source_whose_reason_holds_the_value_shows_none_of_it(
    deploy, placed, landlord
):
    placed.answer = CredentialAnswer(Read.COULDNT_CHECK, reason=f"bad file: {CREDENTIAL}")
    answer = deploy()
    assert answer.answer is Deploy.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)
    assert landlord.sent == []


def test_rule_23_a_credential_source_that_raises_with_the_value_shows_none_of_it(deploy, placed):
    placed.raises = OSError(f"could not open {CREDENTIAL}")
    _shows_none(deploy().reason)


def test_rule_23_a_sender_that_raises_with_the_value_shows_none_of_it(deploy, landlord):
    landlord.raises = ConnectionError(f"reset while sending Bearer {CREDENTIAL}")
    answer = deploy()
    assert answer.answer is Deploy.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)


def test_rule_23_the_calls_reply_never_holds_a_couldnt_check_reason(deploy, landlord):
    landlord.answer(reply(500, f"Traceback: Bearer {CREDENTIAL}".encode()))
    answer = deploy()
    text = call_reply(RESOURCE_NAME, MERGED, answer)
    _shows_none(text, read_reply(text, RESOURCE_NAME, MERGED).reason)
    echoed = DeployAnswer(Deploy.COULDNT_CHECK, reason=f"the landlord said {CREDENTIAL}")
    text = call_reply(RESOURCE_NAME, MERGED, echoed)
    _shows_none(text)
    assert read_reply(text, RESOURCE_NAME, MERGED).reason == COULDNT_DEPLOY


ECHOED = malformed(CREDENTIAL)


@pytest.mark.parametrize("text", ECHOED.values(), ids=ECHOED.keys())
def test_rule_23_no_call_replys_text_reaches_the_reason_its_read_gives(text):
    answer = read_reply(text, RESOURCE_NAME, MERGED)
    assert answer.answer is Deploy.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)
