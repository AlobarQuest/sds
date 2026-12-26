"""The Warden's close on the instance's web application: `POST /closes` gives `close_the_work` the
work's name, the Warden's login token, and the instance's time, and answers with the client's paths'
statuses (HQ decisions D-128 and D-131).
"""

import json

import pytest

from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.values import fingerprint_of
from sds.instance.web.wardens_paths import wardens_paths
from sds.orchestrator.entries import Cancelled, Closed
from sds.orchestrator.stages import Stage
from sds.propose.draft_tries import MOST_TRIES
from tests.instance.web.client_paths.conftest import CantCheck
from tests.orchestrator.close.conftest import WHO_CLOSED
from tests.orchestrator.stuck.conftest import stuck

__all__ = ["stuck"]

REFUSED_AS_NOT_A_CLOSE = (400, {"taken": "refused", "refusal": "NOT_A_REQUEST"})
CANT_CLOSE = (400, {"taken": "refused", "refusal": "CANT_CLOSE"})


def answered(response):
    return response.status_code, response.json()


def closes_of(record, work):
    return [entry for entry in record.entries(work) if type(entry) is Closed]


def test_a_request_that_came_to_the_warden_is_closed(close, came, record):
    assert answered(close()) == (200, {"taken": "stored"})
    [entry] = closes_of(record, came.work)
    assert (entry.stage, entry.round, entry.by) == (Stage.PROPOSE, 1, WHO_CLOSED)


def test_stuck_work_is_closed(close, flow, stuck, record):
    """The stuck work is made in memory with the stuck fixture, then copied to PostgreSQL."""
    raised = stuck()
    for entry in flow.record.kept:
        record.add(entry)
    assert answered(close()) == (200, {"taken": "stored"})
    [entry] = closes_of(record, flow.work)
    assert (entry.stage, entry.round, entry.by) == (Stage.RELEASE, raised.round, WHO_CLOSED)


def test_a_second_close_is_refused_as_cant_close(close, came, record):
    close()
    assert answered(close()) == CANT_CLOSE
    assert len(closes_of(record, came.work)) == 1


def test_a_cancelled_request_is_refused_as_cant_close(close, came, record):
    record.add(Cancelled(work=came.work, stage=Stage.PROPOSE, round=1, by=came.client, at=came.now))
    assert answered(close()) == CANT_CLOSE
    assert closes_of(record, came.work) == []


def test_work_that_didnt_come_to_the_warden_is_refused_as_cant_close(close, at_decide, record):
    assert answered(close()) == CANT_CLOSE
    assert closes_of(record, at_decide.work) == []


def test_a_work_no_entry_names_is_refused_as_no_such_work(close, came):
    response = close({"work": f"{came.work}-not-there"})
    assert answered(response) == (400, {"taken": "refused", "refusal": "NO_SUCH_WORK"})


def test_a_checker_that_couldnt_check_is_503_and_adds_nothing(
    application_with, headers, came, record
):
    response = application_with(wardens_checker=CantCheck()).post(
        "/closes", json={"work": came.work}, headers=headers()
    )
    assert answered(response) == (503, {"taken": "couldn't check"})
    assert closes_of(record, came.work) == []


# Each body names the work, where it can, so only its shape refuses it.
BODIES = {
    "not JSON": lambda work: b"not json at all",
    "a list": lambda work: json.dumps([work]).encode(),
    "a text": lambda work: json.dumps(work).encode(),
    "a repeated name": lambda work: f'{{"work": "{work}", "work": "{work}"}}'.encode(),
    "another field": lambda work: json.dumps({"work": work, "reason": "made-up"}).encode(),
    "no work": lambda work: b"{}",
    "a number": lambda work: b'{"work": 7}',
    "a constant": lambda work: b'{"work": NaN}',
}


@pytest.mark.parametrize("name", BODIES)
def test_a_body_that_isnt_one_close_is_refused_after_the_token_check(
    close, came, record, wardens_checker, token, name
):
    response = close(content=BODIES[name](came.work))
    assert answered(response) == REFUSED_AS_NOT_A_CLOSE
    assert wardens_checker.asked == [token]
    assert closes_of(record, came.work) == []


@pytest.mark.parametrize("name", BODIES)
def test_a_bad_body_with_a_refused_token_is_refused_as_the_login(
    close, headers, came, wardens_checker, name
):
    sent = headers(authorization="Bearer made-up-token-the-checker-doesnt-know")
    response = close(content=BODIES[name](came.work), sent_headers=sent)
    assert answered(response) == (400, {"taken": "refused", "refusal": "LOGIN_REFUSED"})
    assert len(wardens_checker.asked) == 1


class LikeTheCredential(ChangeManagerCredential):
    """A credential that's Change Manager's kind in name only."""


class OpensEverything:
    def opens(self, presented):
        return True


@pytest.mark.parametrize(
    "credential",
    [LikeTheCredential([fingerprint_of("made-up-credential")]), OpensEverything(), None],
    ids=["a subclass", "another kind", "none"],
)
def test_the_path_is_built_only_with_change_managers_credential(
    wardens_checker, record, onboardings, clock, limits, credential
):
    with pytest.raises(ValueError, match="Change Manager's credential"):
        wardens_paths(
            wardens_checker,
            credential,
            record,
            onboardings,
            clock,
            limits=limits,
            draft_tries=MOST_TRIES,
        )
