"""The landlord caller's ask to deploy one of the client's apps at a commit: started, refused, or
couldn't check."""

from typing import Any

import pytest

from sds.identity_and_secrets.landlord_deploy import (
    COMMIT_KEY,
    DEPLOY_PATH,
    STARTED_STATUS,
    Deploy,
    DeployAnswer,
)
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    Refusal,
)
from sds.identity_and_secrets.placed_file import CredentialAnswer
from sds.identity_and_secrets.store import Read
from tests.identity_and_secrets.landlord.conftest import (
    CREDENTIAL,
    HOST,
    MERGED,
    RESOURCE_NAME,
    reply,
)


def test_started_gives_the_name_and_the_commit_asked_for(deploy):
    answer = deploy()
    assert answer.answer is Deploy.STARTED
    assert answer.resource == RESOURCE_NAME
    assert answer.commit == MERGED
    assert answer.refusal is None
    assert answer.reason == ""


def test_the_ask_is_one_post_to_the_path_with_the_name_and_commit_and_the_credential_in_its_header(
    deploy, landlord
):
    deploy()
    [sent] = landlord.sent
    assert (sent.method, sent.host, sent.path) == ("POST", HOST, DEPLOY_PATH)
    assert sent.json == {RESOURCE: RESOURCE_NAME, COMMIT_KEY: MERGED}
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"


def test_a_name_not_on_the_clients_list_is_refused(deploy, landlord):
    answer = deploy("client-b-app")
    assert answer.answer is Deploy.REFUSED
    assert answer.refusal is Refusal.NOT_ON_THE_LIST
    assert answer.resource is None
    assert answer.commit is None
    assert len(landlord.sent) == 1


@pytest.mark.parametrize(
    "name", ["", "Client-A-App", "-client-a", "client_a", "client-a/app", "a" * 64, "a\n", 7, None]
)
def test_a_name_of_the_wrong_shape_is_refused_and_nothing_is_read_or_sent(
    deploy, landlord, placed, name
):
    answer = deploy(name)
    assert answer.answer is Deploy.REFUSED
    assert answer.refusal is Refusal.NOT_A_NAME
    assert landlord.sent == []
    assert placed.reads == 0


@pytest.mark.parametrize(
    "commit",
    [
        MERGED.upper(),
        MERGED[:-1],
        f"{MERGED}0",
        f"{MERGED}\n",
        f" {MERGED}",
        MERGED[:-1] + "g",
        "",
        "main",
        7,
        None,
        MERGED.encode(),
    ],
)
def test_a_commit_that_isnt_40_lowercase_hex_raises_and_nothing_is_read_or_sent(
    deploy, landlord, placed, commit
):
    with pytest.raises(ValueError, match="40 lowercase hex"):
        deploy(commit=commit)
    assert landlord.sent == []
    assert placed.reads == 0


def test_a_bad_commit_raises_even_with_a_bad_name(deploy, landlord):
    with pytest.raises(ValueError, match="40 lowercase hex"):
        deploy("Not A Name", "main")
    assert landlord.sent == []


@pytest.mark.parametrize(
    ("answer", "says"),
    [
        (CredentialAnswer(Read.NOT_THERE), "isn't there"),
        (CredentialAnswer(Read.COULDNT_CHECK, reason="the file can't be read"), "couldn't be read"),
        ("not an answer", "isn't an answer"),
    ],
)
def test_a_credential_that_isnt_the_value_couldnt_check_and_sends_nothing(
    deploy, landlord, placed, answer, says
):
    placed.answer = answer
    result = deploy()
    assert result.answer is Deploy.COULDNT_CHECK
    assert says in result.reason
    assert landlord.sent == []


def test_a_credential_source_that_raises_couldnt_check_naming_only_the_type(
    deploy, landlord, placed
):
    placed.raises = OSError("the placed file at /a/made-up/path")
    result = deploy()
    assert result.answer is Deploy.COULDNT_CHECK
    assert "OSError" in result.reason
    assert "made-up/path" not in result.reason
    assert landlord.sent == []


def test_no_answer_couldnt_check(deploy, landlord):
    landlord.raises = TimeoutError("timed out")
    result = deploy()
    assert result.answer is Deploy.COULDNT_CHECK
    assert "no answer" in result.reason
    assert len(landlord.sent) == 1


@pytest.mark.parametrize("status", [200, 201, 204, 400, 401, 404, 409, 429, 500, 503])
def test_a_status_the_contract_doesnt_name_couldnt_check(deploy, landlord, status):
    landlord.answer(reply(status, {RESOURCE: RESOURCE_NAME, COMMIT_KEY: MERGED}))
    result = deploy()
    assert result.answer is Deploy.COULDNT_CHECK
    assert str(status) in result.reason
    assert result.resource is None
    assert result.commit is None


@pytest.mark.parametrize(
    "refusal", [Refusal.NOT_ON_THE_LIST, Refusal.COMMIT_NOT_ON_BRANCH, Refusal.BUILD_FAILED]
)
def test_each_refusal_the_contract_gives_is_refused_by_name(deploy, landlord, refusal):
    landlord.answer(reply(REFUSED_STATUS, {REFUSED_KEY: refusal.value}))
    answer = deploy()
    assert (answer.answer, answer.refusal) == (Deploy.REFUSED, refusal)


@pytest.mark.parametrize(
    "body",
    [
        {REFUSED_KEY: Refusal.OVER_SHARE.value},
        {REFUSED_KEY: Refusal.COMMIT_NOT_ON_BRANCH.value, RESOURCE: RESOURCE_NAME},
        {REFUSED_KEY: "made-up"},
    ],
)
def test_a_403_that_isnt_one_of_the_deploys_refusals_couldnt_check(deploy, landlord, body):
    landlord.answer(reply(REFUSED_STATUS, body))
    assert deploy().answer is Deploy.COULDNT_CHECK


def test_a_start_echoed_exactly_is_started(deploy, landlord):
    landlord.answer(reply(STARTED_STATUS, {COMMIT_KEY: MERGED, RESOURCE: RESOURCE_NAME}))
    assert deploy().answer is Deploy.STARTED


def test_an_answer_cant_be_read_as_true_or_false(deploy):
    with pytest.raises(TypeError):
        bool(deploy())
    with pytest.raises(TypeError):
        bool(Deploy.STARTED)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": "started", "resource": RESOURCE_NAME, "commit": MERGED},
        {"answer": Deploy.STARTED},
        {"answer": Deploy.STARTED, "resource": RESOURCE_NAME},
        {"answer": Deploy.STARTED, "commit": MERGED},
        {"answer": Deploy.STARTED, "resource": "Not A Name", "commit": MERGED},
        {"answer": Deploy.STARTED, "resource": RESOURCE_NAME, "commit": "main"},
        {"answer": Deploy.STARTED, "resource": RESOURCE_NAME, "commit": MERGED, "reason": "x"},
        {
            "answer": Deploy.STARTED,
            "resource": RESOURCE_NAME,
            "commit": MERGED,
            "refusal": Refusal.NOT_A_NAME,
        },
        {"answer": Deploy.REFUSED},
        {"answer": Deploy.REFUSED, "refusal": "not_a_name"},
        {"answer": Deploy.REFUSED, "refusal": Refusal.NOT_A_NAME, "resource": RESOURCE_NAME},
        {"answer": Deploy.REFUSED, "refusal": Refusal.NOT_A_NAME, "reason": "x"},
        {"answer": Deploy.COULDNT_CHECK},
        {"answer": Deploy.COULDNT_CHECK, "reason": " "},
        {"answer": Deploy.COULDNT_CHECK, "reason": 7},
        {"answer": Deploy.COULDNT_CHECK, "reason": "x", "commit": MERGED},
        {"answer": Deploy.COULDNT_CHECK, "reason": "x", "refusal": Refusal.NOT_ON_THE_LIST},
    ],
)
def test_an_answer_holds_only_what_its_kind_gives(fields: dict[str, Any]):
    with pytest.raises(ValueError):
        DeployAnswer(**fields)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": Deploy.STARTED, "resource": RESOURCE_NAME, "commit": MERGED},
        {"answer": Deploy.REFUSED, "refusal": Refusal.NOT_ON_THE_LIST},
        {"answer": Deploy.COULDNT_CHECK, "reason": "the landlord gave no answer"},
    ],
)
def test_each_kind_of_answer_can_be_made_with_what_it_gives(fields: dict[str, Any]):
    assert DeployAnswer(**fields).answer is fields["answer"]
