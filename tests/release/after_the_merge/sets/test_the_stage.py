"""Release's stage with a statement of settings: after the merge, the head read, each set in the
statement's order, the head read again, then the deploy. A refused set, or a head that moved on
either read, gives the work out as stuck, and nothing is asked after it."""

import pytest

from sds.identity_and_secrets import set_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.modules.github import head_call
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Outcome
from sds.release.deploy import DEPLOY, HEAD_MOVED_LINE
from sds.release.sets import SET_REFUSED_LINE
from tests.release.after_the_merge.conftest import run_with
from tests.release.after_the_merge.deploys.conftest import (
    APP,
    HEADS,
    THE_PART,
    head_reply,
)
from tests.release.after_the_merge.sets.conftest import (
    FIRST,
    HEAD_AGAIN,
    REFUSED_SET,
    SECOND,
    SET_FIRST,
    SET_SECOND,
    VALUES,
    both_set,
    first_set,
    headed,
    headed_again,
    set_reply,
)
from tests.release.conftest import COMMIT, MEMBER


def test_after_the_head_read_the_first_setting_is_set_on_the_members_app():
    returned = run_with(headed(), THE_PART)
    assert returned.outcome is Outcome.CALL
    assert returned.call == ModuleCall(
        name=SET_FIRST,
        ask=set_call.ask(APP, FIRST, VALUES[FIRST]),
        module=SECRET_STORE,
        may_act_on=(MEMBER,),
        may_delete=(),
    )


def test_after_the_first_set_the_second_is_set():
    returned = run_with(first_set(), THE_PART)
    assert returned.call is not None
    assert returned.call.name == SET_SECOND
    assert set_call.asked(returned.call.ask) == (APP, SECOND, VALUES[SECOND])


def test_after_the_last_set_the_head_is_read_again_under_its_own_name():
    returned = run_with(both_set(), THE_PART)
    assert returned.call == ModuleCall(
        name=HEAD_AGAIN,
        ask=head_call.ask(COMMIT),
        module=GITHUB,
        may_act_on=(),
        may_delete=(),
    )


def test_a_head_still_at_the_candidates_commit_goes_on_to_the_deploy():
    returned = run_with(headed_again(), THE_PART)
    assert returned.call is not None
    assert returned.call.name == DEPLOY


def test_a_head_that_moved_after_the_sets_is_stuck_on_the_second_head_read():
    at = both_set().reply(head_reply(HEADS["another"]), name=HEAD_AGAIN)
    returned = run_with(at, THE_PART)
    assert (returned.outcome, returned.line) == (Outcome.STUCK, HEAD_MOVED_LINE)
    assert returned.stuck_on == HEAD_AGAIN
    assert returned.call is None


@pytest.mark.parametrize(
    ("at", "setting", "name"),
    [(headed, FIRST, SET_FIRST), (first_set, SECOND, SET_SECOND)],
    ids=["the first", "the second"],
)
def test_a_refused_set_is_stuck_on_its_reply_and_asks_nothing_after_it(at, setting, name):
    returned = run_with(at().reply(set_reply(setting, REFUSED_SET), name=name), THE_PART)
    assert (returned.outcome, returned.line) == (Outcome.STUCK, SET_REFUSED_LINE)
    assert returned.stuck_on == name
    assert returned.call is None
