"""Rule 23 for an app that deploys: nothing Release gives back holds a reply's text, the landlord's
or GitHub's words, or the app's address. Only the running-commit read's own ask holds the address,
since the module reads only the address its piece of work names (rule 25)."""

import pytest

from sds.orchestrator.calls import Reply
from sds.orchestrator.this_round import TRIES
from sds.release.calls import CouldntCheckError
from sds.release.deploy import DEPLOY, HEAD, READ
from tests.release.after_the_merge.conftest import run_with
from tests.release.after_the_merge.deploys.conftest import (
    COULDNT_DEPLOY,
    COULDNT_READ,
    HEADS,
    HOST,
    PATH,
    REFUSED,
    THE_PART,
    deploy_reply,
    head_reply,
    headed,
    merged,
    read_name,
    reported,
    running_reply,
    started,
    tried,
)
from tests.release.conftest import COMMIT, MARKER, MODULE_ACTOR, TIP

GIVEN_BACK = {
    "the head read": merged,
    "the deploy": headed,
    "the running-commit read": started,
    "stuck": lambda: headed().reply(deploy_reply(REFUSED), name=DEPLOY),
    "stuck on a moved head": lambda: merged().reply(head_reply(HEADS["another"]), name=HEAD),
    "a later read": lambda: started().reply(running_reply(reported(TIP)), name=READ),
    "done": lambda: started().reply(running_reply(), name=READ),
}


def said(returned):
    """Everything given back but the call's ask."""
    call = returned.call
    return " ".join(
        [
            returned.line,
            str(returned.stuck_on),
            *returned.names,
            *(value for fact in returned.facts for value in fact),
            *(() if call is None else (call.name, call.module, *call.may_act_on)),
        ]
    )


@pytest.mark.parametrize("at", GIVEN_BACK.values(), ids=GIVEN_BACK.keys())
def test_rule_23_no_line_name_or_reason_holds_the_apps_address(at):
    text = said(run_with(at(), THE_PART))
    assert HOST not in text
    assert PATH not in text
    assert THE_PART.app not in text


def test_rule_23_only_the_reads_own_ask_holds_the_address():
    for at in (merged, headed):
        call = run_with(at(), THE_PART).call
        assert call is not None
        assert HOST not in call.ask
    call = run_with(started(), THE_PART).call
    assert call is not None
    assert HOST in call.ask


def test_rule_23_the_refusal_stays_in_the_deploys_reply():
    returned = run_with(headed().reply(deploy_reply(REFUSED), name=DEPLOY), THE_PART)
    assert REFUSED.refusal is not None
    assert REFUSED.refusal.value not in said(returned)


SPENT = {
    "the head read": (merged, HEAD, lambda: head_reply(HEADS["couldn't check"])),
    "the deploy": (headed, DEPLOY, lambda: deploy_reply(COULDNT_DEPLOY)),
    "the running-commit read": (started, READ, lambda: running_reply(COULDNT_READ)),
}


@pytest.mark.parametrize("case", SPENT.values(), ids=SPENT.keys())
def test_rule_23_the_last_tries_error_holds_no_reason_or_address(case):
    at, name, reply = case
    at = at()
    for number in range(1, TRIES + 1):
        at.reply(reply(), name=tried(name, number))
    with pytest.raises(CouldntCheckError) as raised:
        run_with(at, THE_PART)
    assert MARKER not in str(raised.value)
    assert HOST not in str(raised.value)


@pytest.mark.parametrize("at", [merged, headed, started], ids=["head", "deploy", "read"])
def test_rule_23_an_unreadable_reply_is_never_repeated(at):
    name = {merged: HEAD, headed: DEPLOY, started: READ}[at]
    at = at().reply(Reply(by=MODULE_ACTOR, data=f"{MARKER} {HOST}"), name=name)
    with pytest.raises(CouldntCheckError) as raised:
        run_with(at, THE_PART)
    assert MARKER not in str(raised.value)
    assert HOST not in str(raised.value)


def test_rule_23_a_later_read_names_no_commit_it_reported():
    at = started().reply(running_reply(reported(TIP)), name=READ)
    returned = run_with(at, THE_PART)
    assert returned.call is not None
    assert returned.call.name == read_name(2)
    assert TIP not in said(returned)


def test_rule_23_the_moved_head_stays_in_the_head_reads_reply():
    at = merged().reply(head_reply(HEADS["another"]), name=HEAD)
    returned = run_with(at, THE_PART)
    assert HEADS["another"].value == TIP
    assert TIP not in said(returned)
    assert COMMIT not in said(returned)
