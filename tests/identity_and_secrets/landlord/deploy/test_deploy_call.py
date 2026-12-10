"""The landlord's deploy as a call: the ask and the reply both ways, for each of the deploy's
answers, and a couldn't check in fixed words for each reply of another shape."""

import json
import secrets

import pytest

from sds.identity_and_secrets.deploy_call import (
    COULDNT_DEPLOY,
    REASONS,
    ask,
    asked,
    read_reply,
    reply,
)
from sds.identity_and_secrets.landlord_deploy import Deploy, DeployAnswer
from sds.identity_and_secrets.landlord_replies import MODULE
from tests.identity_and_secrets.landlord.conftest import MERGED, RESOURCE_NAME
from tests.identity_and_secrets.landlord.deploy.conftest import (
    ANSWERS,
    MARKER,
    OTHER_COMMIT,
    malformed,
)

MALFORMED = malformed(MARKER)
NOT_NAMES = ["", RESOURCE_NAME.upper(), f"{RESOURCE_NAME} ", "-app", None, 7]
NOT_COMMITS = ["", "main", MERGED[:7], MERGED.upper(), f"{MERGED}\n", None, 7]


def test_a_call_to_the_landlord_is_a_call_to_the_secret_store_module():
    assert MODULE == "secret-store"


def test_the_ask_comes_back_as_its_name_and_commit():
    resource, commit = f"app-{secrets.token_hex(4)}", secrets.token_hex(20)
    assert asked(ask(resource, commit)) == (resource, commit)


def test_the_ask_names_only_the_name_and_the_commit():
    assert json.loads(ask(RESOURCE_NAME, MERGED)) == {"resource": RESOURCE_NAME, "commit": MERGED}


@pytest.mark.parametrize("resource", NOT_NAMES)
def test_an_ask_names_only_a_landlord_name(resource):
    with pytest.raises(ValueError):
        ask(resource, MERGED)


@pytest.mark.parametrize("commit", NOT_COMMITS)
def test_an_ask_names_only_a_commit(commit):
    with pytest.raises(ValueError):
        ask(RESOURCE_NAME, commit)


@pytest.mark.parametrize(
    "text",
    [
        None,
        ask(RESOURCE_NAME, MERGED).encode(),
        "",
        f"not json {MARKER}",
        json.dumps([MARKER]),
        json.dumps({"resource": RESOURCE_NAME}),
        json.dumps({"resource": RESOURCE_NAME, "commit": MERGED, "detail": MARKER}),
        json.dumps({"resource": f"{MARKER} !", "commit": MERGED}),
        json.dumps({"resource": RESOURCE_NAME, "commit": MARKER}),
        json.dumps({"resource": [MARKER], "commit": MERGED}),
        ask(RESOURCE_NAME, MERGED)[:-1] + f',"resource":"{MARKER}"}}',
    ],
)
def test_an_ask_of_another_shape_is_refused_without_repeating_it(text):
    with pytest.raises(ValueError) as refused:
        asked(text)
    assert MARKER not in str(refused.value)


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_each_answer_comes_back_as_it_was(answer):
    read = read_reply(reply(RESOURCE_NAME, MERGED, answer), RESOURCE_NAME, MERGED)
    assert (read.answer, read.resource, read.commit, read.refusal) == (
        answer.answer,
        answer.resource,
        answer.commit,
        answer.refusal,
    )


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_a_reply_holds_the_name_the_commit_the_answer_and_a_refusals_value(answer):
    refused = {} if answer.refusal is None else {"refused": answer.refusal.value}
    assert (
        json.loads(reply(RESOURCE_NAME, MERGED, answer))
        == {
            "resource": RESOURCE_NAME,
            "commit": MERGED,
            "answer": answer.answer.value,
        }
        | refused
    )


def test_couldnt_check_comes_back_with_the_fixed_reason():
    read = read_reply(
        reply(RESOURCE_NAME, MERGED, ANSWERS["couldn't check"]), RESOURCE_NAME, MERGED
    )
    assert read == DeployAnswer(Deploy.COULDNT_CHECK, reason=COULDNT_DEPLOY)


def test_the_same_answer_gives_the_same_text():
    one = DeployAnswer(Deploy.COULDNT_CHECK, reason="one reason")
    other = DeployAnswer(Deploy.COULDNT_CHECK, reason="another reason")
    assert reply(RESOURCE_NAME, MERGED, one) == reply(RESOURCE_NAME, MERGED, other)


@pytest.mark.parametrize("answer", [None, "started", Deploy.STARTED, {"answer": "started"}])
def test_a_reply_holds_only_a_deploys_answer(answer):
    with pytest.raises(ValueError):
        reply(RESOURCE_NAME, MERGED, answer)


@pytest.mark.parametrize(
    ("resource", "commit"), [("client-b-app", MERGED), (RESOURCE_NAME, OTHER_COMMIT)]
)
def test_a_start_about_another_name_or_commit_is_refused(resource, commit):
    with pytest.raises(ValueError):
        reply(resource, commit, ANSWERS["started"])


@pytest.mark.parametrize(
    ("resource", "commit"),
    [(each, MERGED) for each in NOT_NAMES] + [(RESOURCE_NAME, each) for each in NOT_COMMITS],
)
def test_a_reply_and_its_read_name_only_a_landlord_name_and_a_commit(resource, commit):
    with pytest.raises(ValueError):
        reply(resource, commit, ANSWERS["couldn't check"])
    with pytest.raises(ValueError):
        read_reply(reply(RESOURCE_NAME, MERGED, ANSWERS["started"]), resource, commit)


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_a_reply_of_another_shape_couldnt_check_in_fixed_words(text):
    read = read_reply(text, RESOURCE_NAME, MERGED)
    assert read.answer is Deploy.COULDNT_CHECK
    assert read.reason in REASONS
    assert MARKER not in read.reason


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
@pytest.mark.parametrize(
    ("resource", "commit"), [("client-b-app", MERGED), (RESOURCE_NAME, OTHER_COMMIT)]
)
def test_a_reply_about_another_app_or_commit_couldnt_check(answer, resource, commit):
    read = read_reply(
        reply(resource, commit, _about(answer, resource, commit)), RESOURCE_NAME, MERGED
    )
    assert read.answer is Deploy.COULDNT_CHECK
    assert read.reason in REASONS


def _about(answer: DeployAnswer, resource: str, commit: str) -> DeployAnswer:
    if answer.answer is Deploy.STARTED:
        return DeployAnswer(Deploy.STARTED, resource=resource, commit=commit)
    return answer
