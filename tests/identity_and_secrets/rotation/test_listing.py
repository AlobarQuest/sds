"""What the instance lists as Change Manager's credential, by its record: the secret's value alone,
or both of a rotation's while one hasn't ended, and never more. What can't be read is couldn't
check, never no rotation."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.placing_turn import PlacingTurn
from sds.identity_and_secrets.rotation_call import Outcome, Step, Why, read_reply
from sds.identity_and_secrets.rotation_listing import (
    CredentialUnreadError,
    ListingInTurn,
    listed_by_the_record,
)
from sds.identity_and_secrets.values import SecretValue
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import WhyRotate
from sds.orchestrator.stages import Stage
from tests.identity_and_secrets.rotation.conftest import NEW, OLD, SECRET
from tests.members_and_directives.rotation.conftest import RotationFlow

OTHER = SecretValue("made-up-other-value")


@pytest.fixture
def flow(world):
    flow = RotationFlow(world)
    flow.report(WhyRotate.EXPOSED)
    return flow


def listed(flow):
    vault = flow.world.vault
    return set(listed_by_the_record(flow.record, vault, vault))


def temporary_of(flow):
    [found] = [
        each for each, (_, name, _) in flow.world.vault.temporaries.items() if name == SECRET
    ]
    return found


def test_before_a_new_value_is_made_the_secrets_value_is_listed_alone(flow):
    flow.run_to(Stage.MAKE)

    assert listed(flow) == {OLD.fingerprint}
    assert "read temporary" not in flow.world.vault.asked


@pytest.mark.parametrize("stage", [Stage.VERIFY, Stage.RELEASE, Stage.WATCH_AND_REPORT])
def test_from_make_until_the_rotation_ends_both_values_are_listed(flow, stage):
    flow.run_to(stage)
    assert listed(flow) == {OLD.fingerprint, NEW.fingerprint}

    assert flow.run().kind is StepKind.FINISHED
    assert listed(flow) == {NEW.fingerprint}


def test_a_value_the_record_doesnt_name_isnt_listed(flow):
    flow.run_to(Stage.RELEASE)
    vault = flow.world.vault
    vault.temporaries[temporary_of(flow)] = (flow.work, SECRET, OTHER)

    assert listed(flow) == {OLD.fingerprint}


def test_no_more_than_the_rotations_two_are_listed(flow):
    flow.step_until(lambda: flow.asked_for(Step.SWITCH))
    flow.world.vault.main[SECRET] = OTHER

    assert listed(flow) == {OLD.fingerprint, NEW.fingerprint}


def test_a_value_the_store_lost_is_listed_while_change_manager_may_hold_it(flow):
    flow.run_to(Stage.RELEASE)
    lost = temporary_of(flow)
    del flow.world.vault.temporaries[lost]
    assert listed(flow) == {OLD.fingerprint}
    flow.world.vault.temporaries[lost] = (flow.work, SECRET, NEW)

    flow.step_until(lambda: flow.asked_for(Step.SWITCH))
    del flow.world.vault.temporaries[lost]
    assert listed(flow) == {OLD.fingerprint, NEW.fingerprint}


def unread(flow):
    with pytest.raises(CredentialUnreadError) as raised:
        listed(flow)
    for value in (OLD, NEW):
        assert value.reveal() not in str(raised.value)
        assert value.fingerprint.sha256 not in str(raised.value)
    return raised.value


@pytest.mark.parametrize("operation", ["read", "read temporary"])
def test_a_store_that_cant_be_read_is_couldnt_check(flow, operation):
    flow.run_to(Stage.RELEASE)
    flow.world.vault.fail.add(operation)

    assert unread(flow).answer is Answer.COULDNT_CHECK


def test_a_secret_that_isnt_there_is_failed(flow):
    flow.world.vault.main.clear()

    assert unread(flow).answer is Answer.FAILED


def broken(*_asked):
    raise OSError(OLD.reveal())


@pytest.mark.parametrize("part", ["works", "entries"])
def test_a_record_that_cant_be_read_is_couldnt_check_and_never_no_rotation(flow, monkeypatch, part):
    monkeypatch.setattr(flow.record, part, broken)

    why = unread(flow)

    assert why.answer is Answer.COULDNT_CHECK
    assert "OSError" in why.why


@pytest.mark.parametrize("other", ["a request", 'reported fact: ["a", "b", "c"]'])
def test_another_works_entries_arent_read(flow, monkeypatch, other):
    monkeypatch.setattr(flow.record, "works", lambda: (other,))
    monkeypatch.setattr(flow.record, "entries", broken)

    assert listed(flow) == {OLD.fingerprint}


@pytest.fixture
def listing(flow):
    """The listing a new process keeps, which started before the rotation did."""
    vault, turn = flow.world.vault, PlacingTurn(lambda: 0.0)
    credential = ChangeManagerCredential([OLD.fingerprint])
    return credential, ListingInTurn(credential, flow.record, vault, vault, turn), turn


def test_a_new_runners_first_run_lists_what_the_process_before_it_moved_on_to(flow, listing):
    credential, keeps, _turn = listing
    flow.step_until(lambda: flow.asked_for(Step.SWITCH))

    assert keeps.run() is Answer.PASSED

    assert credential.opens(OLD) and credential.opens(NEW)


def test_a_later_run_leaves_a_rotation_to_its_steps_and_lists_one_once_it_ended(flow, listing):
    credential, keeps, _turn = listing
    keeps.run()
    flow.step_until(lambda: flow.asked_for(Step.SWITCH))
    credential.relist([NEW.fingerprint])
    assert keeps.run() is Answer.PASSED
    assert not credential.opens(OLD)

    credential.relist([OLD.fingerprint, NEW.fingerprint])
    flow.run()
    assert keeps.run() is Answer.PASSED
    assert credential.opens(NEW) and not credential.opens(OLD)


def test_what_an_ended_rotation_left_listed_is_gone_once_the_next_has_started(flow, listing):
    credential, keeps, _turn = listing
    keeps.run()
    flow.run_to(Stage.MAKE)
    credential.relist([OLD.fingerprint, OTHER.fingerprint])

    assert keeps.run() is Answer.PASSED

    assert credential.opens(OLD) and not credential.opens(OTHER)


def test_a_stuck_switchs_value_that_another_rotations_delete_took_away_is_listed_again(
    flow, listing
):
    credential, keeps, _turn = listing
    keeps.run()
    flow.step_until(lambda: flow.asked_for(Step.SWITCH))
    flow.world.change_manager.takes = False
    flow.world.change_manager.refuse.add(OLD.reveal())
    assert flow.run().kind is StepKind.STUCK
    credential.relist([OLD.fingerprint])

    assert keeps.run() is Answer.PASSED

    assert credential.opens(OLD) and credential.opens(NEW)


def test_nothing_is_listed_while_a_switch_has_the_turn(flow, listing):
    credential, keeps, turn = listing
    flow.world.vault.main[SECRET] = NEW
    with turn.for_a_switch():
        assert keeps.run() is Answer.PASSED
    assert credential.opens(OLD) and not credential.opens(NEW)


def test_a_run_that_couldnt_check_leaves_the_listing_and_is_asked_again(flow, listing):
    credential, keeps, _turn = listing
    flow.step_until(lambda: flow.asked_for(Step.SWITCH))
    flow.world.vault.fail.add("read temporary")
    assert keeps.run() is Answer.COULDNT_CHECK
    assert credential.opens(OLD) and not credential.opens(NEW)

    flow.world.vault.fail.clear()
    assert keeps.run() is Answer.PASSED
    assert credential.opens(NEW)


OF_THE_STEP = '"secret":"change_manager_credential","temporary":"t-1"'
KEPT_BEFORE = (
    f'{{"kept":"k-1","new":"{NEW.fingerprint.sha256}","old":"{OLD.fingerprint.sha256}",'
    f'"outcome":"done","rotation":"keep a copy of the old value",{OF_THE_STEP}}}'
)
FAILED_BEFORE = (
    f'{{"outcome":"failed","rotation":"switch to the new value",{OF_THE_STEP},'
    '"why":"the store doesn\'t hold the temporary secret\'s value"}'
)


def test_replies_the_record_held_before_still_read():
    done = read_reply(Step.KEEP, SECRET, "t-1", KEPT_BEFORE)
    assert (done.outcome, done.kept, done.old) == (Outcome.DONE, "k-1", OLD.fingerprint)
    failed = read_reply(Step.SWITCH, SECRET, "t-1", FAILED_BEFORE)
    assert (failed.outcome, failed.why) == (Outcome.FAILED, Why.NO_TEMPORARY_VALUE)
