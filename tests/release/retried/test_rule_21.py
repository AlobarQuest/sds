"""Rule 21 for a refused set: the Warden's retry restarts the tries and asks the head, each set,
the head again, and the deploy again, in that order, each under the retry's name."""

from sds.orchestrator.conveyor import StepKind
from sds.release.deploy import DEPLOY, HEAD
from sds.release.health_before import HEALTH
from sds.release.stage import PUT
from tests.release.after_the_merge.deploys.conftest import retried, tried
from tests.release.after_the_merge.sets.conftest import (
    COULDNT_SET,
    FIRST,
    HEAD_AGAIN,
    REFUSED_SET,
    SECOND,
    SET_FIRST,
    SET_SECOND,
    VALUES,
    Setting,
)


def refused_then_retried():
    """On the conveyor, the second set is refused, so the work is stuck on it, and the Warden
    retries it."""
    setting = Setting()
    setting.answers = {SET_SECOND: REFUSED_SET}
    flow = setting.steps_to(SET_SECOND)
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.STUCK
    [stuck] = setting.stuck()
    assert stuck.call_name == SET_SECOND
    setting.retry(SET_SECOND)
    return setting


def test_rule_21_the_wardens_retry_asks_the_head_each_set_the_head_again_then_the_deploy():
    setting = refused_then_retried()
    setting.steps_to(retried(DEPLOY, 1))
    names = setting.names()
    assert names[names.index(SET_SECOND) + 1 :] == [
        retried(HEALTH, 1),
        retried(PUT, 1),
        retried(HEAD, 1),
        retried(SET_FIRST, 1),
        retried(SET_SECOND, 1),
        retried(HEAD_AGAIN, 1),
        retried(DEPLOY, 1),
    ]


def test_rule_21_each_set_after_the_retry_asks_the_same_value_again():
    setting = refused_then_retried()
    setting.steps_to(retried(HEAD_AGAIN, 1))
    assert setting.sets_placed()[-2:] == setting.sets_placed()[:2]
    assert [value for _, _, value in setting.sets_placed()[-2:]] == [VALUES[FIRST], VALUES[SECOND]]


def test_rule_21_the_wardens_retry_restarts_the_sets_tries():
    setting = refused_then_retried()
    again = retried(SET_FIRST, 1)
    setting.answers[again] = COULDNT_SET
    setting.steps_to(tried(again, 2))
    assert setting.names()[-2:] == [again, tried(again, 2)]


def test_rule_21_no_set_is_asked_twice_under_one_name_across_the_retry():
    setting = refused_then_retried()
    setting.steps_to(retried(DEPLOY, 1))
    names = setting.names()
    assert len(names) == len(set(names))
