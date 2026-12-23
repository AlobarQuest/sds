"""A rotation whose process stopped between two of its steps finishes in the next one, or ends with
a record that's true: Change Manager reaches the instance after the restart, whichever value it
holds, and the Warden's retry, which comes through it, arrives."""

import pytest

from sds.identity_and_secrets.rotation_call import Step, Why
from sds.orchestrator.entries import Called, StageLine
from sds.orchestrator.kind_of_work import WHY_RELEASE_FAILED, WhyReleaseFailed
from sds.orchestrator.stages import Stage
from tests.instance.run.rotation_finishes.conftest import COPY, MAIN, OLD, TEMPORARY


def rotated(rotating):
    """The rotation finished: the new value is everywhere, and the old one nowhere."""
    new = rotating.main
    assert new != OLD
    assert rotating.holds == new
    assert rotating.reaches()
    assert not rotating.credential.opens(OLD)
    assert rotating.temporaries(TEMPORARY) == rotating.temporaries(COPY) == []


def tries_used(rotating):
    return len(rotating.switches()) == 3


@pytest.mark.parametrize("restarts", [True, False], ids=["restarted", "not restarted"])
@pytest.mark.parametrize("refused", [MAIN, TEMPORARY])
def test_a_store_that_takes_no_writes_during_the_switch(rotating, refused, restarts):
    rotating.refused = {refused}
    assert not rotating.passes(until=lambda: tries_used(rotating))
    assert tries_used(rotating)
    assert rotating.holds != OLD
    if restarts:
        rotating.restart()
    assert rotating.reaches()

    rotating.refused = set()
    rotating.retry()

    assert rotating.passes()
    rotated(rotating)


@pytest.mark.parametrize("write", [MAIN, TEMPORARY])
def test_a_process_that_stopped_before_either_of_the_swaps_writes(rotating, write):
    rotating.stop_before = write
    assert not rotating.passes()
    assert rotating.process.stopped
    new = rotating.holds
    assert (rotating.main == new) is (write == TEMPORARY)

    rotating.restart()
    assert rotating.reaches()

    assert rotating.passes()
    rotated(rotating)
    assert rotating.holds == new


def test_a_temporary_gone_before_the_switch_is_a_failed_round_and_the_next_finishes(rotating):
    asked = Step.SWITCH.value
    rotating.passes(until=lambda: any(each.name == asked for each in rotating.of(Called)))
    rotating.lose_the_temporary()
    rotating.restart()
    assert rotating.reaches()

    assert rotating.passes()

    rotated(rotating)
    [failed] = [
        each for each in rotating.of(StageLine) if (each.stage, each.round) == (Stage.RELEASE, 1)
    ]
    assert WHY_RELEASE_FAILED.read(failed.facts) is WhyReleaseFailed.THE_OLD_VALUE_IS_BACK
    assert Why.NO_TEMPORARY_VALUE.value in failed.line
    assert Why.NO_TEMPORARY_VALUE.value in rotating.switches()[0].reply.data


@pytest.mark.parametrize("refused", [MAIN, TEMPORARY])
def test_a_temporary_gone_after_the_new_value_was_placed_puts_the_old_one_back(rotating, refused):
    rotating.refused = {refused}
    rotating.passes(until=lambda: len(rotating.switches()) == 1)
    new = rotating.holds
    assert new != OLD
    rotating.lose_the_temporary()
    rotating.refused = set()
    rotating.restart()
    assert rotating.reaches()

    assert rotating.passes()

    rotated(rotating)
    assert rotating.holds != new
    assert OLD.reveal() in rotating.landlord.places


def test_a_retry_after_the_copy_was_kept_uses_that_copy(rotating):
    """The process stopped between the swap's two writes, and then no write was taken: the secret
    and the temporary both hold the new value, and only the copy holds the old one."""
    rotating.stop_before = TEMPORARY
    rotating.passes()
    [kept] = rotating.temporaries(COPY)
    rotating.restart()
    rotating.refused = {TEMPORARY}
    rotating.passes(until=lambda: tries_used(rotating))
    rotating.restart()
    assert rotating.reaches()
    rotating.refused = set()
    rotating.retry()
    [still] = rotating.temporaries(COPY)
    assert (still.id, still.value) == (kept.id, OLD.reveal())

    assert rotating.passes()

    rotated(rotating)
    created = [
        call
        for call in rotating.bitwarden.sdk.calls
        if call[0] == "create" and "_kept-" in call[1][1]
    ]
    assert len(created) == 1
