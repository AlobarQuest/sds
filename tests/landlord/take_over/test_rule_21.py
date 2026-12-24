"""Rule 21, the takeover's part: a run can be made again without harm, whatever stopped the last
one, and never two at once."""

import fcntl

import pytest

from sds.checks.result import Answer
from sds.landlord.docker_proof import NewProof
from sds.landlord.state_files import TAKE_OVER_LOCK
from tests.landlord.take_over.conftest import DATABASE, IMAGE, TABLES, proof_labels

LEFT = "proof-" + "ab" * 16


def test_rule_21_a_second_run_proves_a_new_backup_and_keeps_it(taking):
    assert taking.run().answer is Answer.PASSED
    first = taking.kept()
    taking.landlord.launches.now.move(60)
    assert taking.run().answer is Answer.PASSED
    second = taking.kept()
    assert second["fingerprint"] == first["fingerprint"]
    keys = [each["proofs"][0]["backup"]["key"] for each in (first, second)]
    assert keys[0] != keys[1] and set(keys) <= set(taking.objects)
    assert second["proofs"][0]["tables"] == TABLES
    assert taking.docker.proofs == {}


@pytest.mark.parametrize("at", ["pg_isready", "CREATE DATABASE", "pg_restore"])
def test_rule_21_an_interrupted_run_removes_what_it_made_and_can_be_run_again(taking, at):
    def interrupt(command):
        told = " ".join(command)
        # What makes the database is on the command's standard input.
        if at in told or (at == "CREATE DATABASE" and "--dbname=postgres" in told):
            raise KeyboardInterrupt

    taking.docker.before = interrupt
    with pytest.raises(KeyboardInterrupt):
        taking.run()
    [created] = [name for what, name in taking.docker.did if what == "create"]
    assert taking.docker.did[-1] == ("remove", created)
    assert taking.docker.proofs == {}
    taking.docker.before = lambda command: None
    assert taking.run().answer is Answer.PASSED


def test_rule_21_what_a_killed_run_left_is_removed_by_the_next(taking):
    taking.docker.proofs[LEFT] = NewProof(IMAGE, {}, proof_labels(), 1, 1)
    assert taking.run(databases=()).answer is Answer.PASSED
    assert taking.docker.did == [("remove", LEFT)]


def test_rule_21_a_container_that_cant_be_removed_is_left_to_the_next_run(taking):
    taking.docker.failing.add("remove_container")
    assert taking.run().answer is Answer.PASSED
    [left] = taking.docker.proofs
    taking.docker.failing.clear()
    assert taking.run(databases=()).answer is Answer.PASSED
    assert taking.docker.did[-1] == ("remove", left)


def test_rule_21_a_run_beside_another_is_couldnt_check_and_touches_nothing(taking):
    taking.docker.proofs[LEFT] = NewProof(IMAGE, {}, proof_labels(), 1, 1)
    with (taking.state / TAKE_OVER_LOCK).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        result = taking.run()
    assert result.answer is Answer.COULDNT_CHECK
    assert "another one is running" in result.reason
    assert (taking.docker.did, taking.docker.ran_in, taking.objects) == ([], [], {})
    assert DATABASE in taking.docker.standing
