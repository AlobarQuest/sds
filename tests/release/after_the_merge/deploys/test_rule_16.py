"""Rule 16 for an app that deploys: a reply the module didn't give, to the head read, the deploy,
or a running-commit read, is refused by name, and never asked again. SDS doesn't take a person's
word that a head, a deploy, or a running commit is what it says."""

import pytest

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.running_commit.call import MODULE as RUNNING_COMMIT
from sds.release.calls import NotByTheModuleError
from sds.release.deploy import DEPLOY, HEAD, READ
from tests.release.after_the_merge.conftest import run_with
from tests.release.after_the_merge.deploys.conftest import (
    COULDNT_DEPLOY,
    COULDNT_READ,
    HEADS,
    THE_PART,
    deploy_reply,
    head_reply,
    headed,
    merged,
    read_name,
    reported,
    running_reply,
    started,
)
from tests.release.conftest import CLIENT, MODULE_ACTOR, TIP, WORK

BY_A_PERSON = {
    "the head read": (merged, HEAD, GITHUB, lambda by: head_reply(by=by)),
    "the deploy": (headed, DEPLOY, SECRET_STORE, lambda by: deploy_reply(by=by)),
    "the running-commit read": (started, READ, RUNNING_COMMIT, lambda by: running_reply(by=by)),
    "a couldn't check of the head read": (
        merged,
        HEAD,
        GITHUB,
        lambda by: head_reply(HEADS["couldn't check"], by=by),
    ),
    "a couldn't check of the deploy": (
        headed,
        DEPLOY,
        SECRET_STORE,
        lambda by: deploy_reply(COULDNT_DEPLOY, by=by),
    ),
    "a couldn't check of the read": (
        started,
        READ,
        RUNNING_COMMIT,
        lambda by: running_reply(COULDNT_READ, by=by),
    ),
}


@pytest.mark.parametrize("case", BY_A_PERSON.values(), ids=BY_A_PERSON.keys())
def test_rule_16_a_persons_reply_standing_in_for_the_module_is_refused(case):
    at, name, module, reply = case
    at = at().reply(reply(CLIENT), name=name, stood_in_for=module)
    with pytest.raises(NotByTheModuleError) as raised:
        run_with(at, THE_PART)
    assert str(raised.value).startswith(f"{WORK}: ")


@pytest.mark.parametrize("case", BY_A_PERSON.values(), ids=BY_A_PERSON.keys())
def test_rule_16_a_module_standing_in_is_refused_too(case):
    at, name, module, reply = case
    at = at().reply(reply(MODULE_ACTOR), name=name, stood_in_for=module)
    with pytest.raises(NotByTheModuleError):
        run_with(at, THE_PART)


def test_rule_16_a_persons_reply_to_a_later_read_is_refused():
    at = started().reply(running_reply(reported(TIP)), name=READ)
    at.reply(running_reply(by=CLIENT), name=read_name(2), stood_in_for=RUNNING_COMMIT)
    with pytest.raises(NotByTheModuleError):
        run_with(at, THE_PART)
