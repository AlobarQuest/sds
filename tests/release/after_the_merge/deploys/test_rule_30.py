"""Rule 30 for an app that deploys: each reply is checked before it's used. One about another
commit, app, host, or path, or of any other shape, is couldn't check by name, and never asked
again."""

import pytest

from sds.identity_and_secrets.deploy_call import NOT_AN_OBJECT, NOT_ASKED
from sds.modules.running_commit import call as running_commit
from sds.orchestrator.calls import Reply
from sds.release.calls import CouldntCheckError
from sds.release.deploy import DEPLOY, HEAD, READ
from tests.release.after_the_merge.conftest import run_with
from tests.release.after_the_merge.deploys.conftest import (
    THE_PART,
    deploy_reply,
    head_reply,
    headed,
    merged,
    running_reply,
    started,
)
from tests.release.conftest import EARLIER_COMMIT, MARKER, MODULE_ACTOR, WORK

ABOUT_ANOTHER = {
    "a head read about another commit": (merged, HEAD, lambda: head_reply(asked=EARLIER_COMMIT)),
    "a deploy of another app": (
        headed,
        DEPLOY,
        lambda: deploy_reply(app="app-b-web"),
    ),
    "a deploy at another commit": (
        headed,
        DEPLOY,
        lambda: deploy_reply(commit=EARLIER_COMMIT),
    ),
    "a read at another host": (started, READ, lambda: running_reply(host="app-b.example.com")),
    "a read at another path": (started, READ, lambda: running_reply(path="/other")),
}

NOT_A_REPLY = {
    "the head read": (merged, HEAD),
    "the deploy": (headed, DEPLOY),
    "the running-commit read": (started, READ),
}


@pytest.mark.parametrize("case", ABOUT_ANOTHER.values(), ids=ABOUT_ANOTHER.keys())
def test_rule_30_a_reply_about_what_wasnt_asked_is_couldnt_check(case):
    at, name, reply = case
    at = at().reply(reply(), name=name)
    with pytest.raises(CouldntCheckError) as raised:
        run_with(at, THE_PART)
    assert str(raised.value).startswith(f"{WORK}: Release couldn't check ")


def test_rule_30_a_deploy_about_another_app_says_so_in_fixed_words():
    at = headed().reply(deploy_reply(app="app-b-web"), name=DEPLOY)
    with pytest.raises(CouldntCheckError) as raised:
        run_with(at, THE_PART)
    assert str(raised.value) == (
        f"{WORK}: Release couldn't check the deploy's reply, because {NOT_ASKED}"
    )


@pytest.mark.parametrize("case", NOT_A_REPLY.values(), ids=NOT_A_REPLY.keys())
def test_rule_30_a_reply_that_isnt_one_is_couldnt_check_and_never_repeats_it(case):
    at, name = case
    at = at().reply(Reply(by=MODULE_ACTOR, data=f"not json {MARKER}"), name=name)
    with pytest.raises(CouldntCheckError) as raised:
        run_with(at, THE_PART)
    assert MARKER not in str(raised.value)


def test_rule_30_the_deploys_unreadable_reply_names_its_fixed_reason():
    at = headed().reply(Reply(by=MODULE_ACTOR, data=MARKER), name=DEPLOY)
    with pytest.raises(CouldntCheckError) as raised:
        run_with(at, THE_PART)
    assert str(raised.value).endswith(NOT_AN_OBJECT)


def test_rule_30_a_read_whose_commit_isnt_one_is_couldnt_check():
    data = (
        f'{{"host":"{THE_PART.running_commit_host}","path":"/version",'
        f'"answer":"reported","commit":"{MARKER}"}}'
    )
    at = started().reply(Reply(by=MODULE_ACTOR, data=data), name=READ)
    with pytest.raises(CouldntCheckError) as raised:
        run_with(at, THE_PART)
    assert str(raised.value).endswith(running_commit.NOT_A_COMMIT)
    assert MARKER not in str(raised.value)
