"""Rule 21: a step run a second time does no harm. Onboarding a moved app that was stopped before
its entry was on the record is finished by running it again, and it's onboarded once."""

import json

from sds.members_and_directives.onboard import Step
from sds.record.member_parts import Onboarded
from tests.members_and_directives.onboarding.take_over.conftest import (
    KEPT,
    TAKES_OVER,
    move_shown,
)


def test_rule_21_onboarding_a_moved_app_is_finished_by_running_it_again(
    run, approved, record, landlord, monkeypatch
):
    moved = json.dumps(move_shown(record))

    def interrupted(entry):
        raise OSError("made-up-row-text")

    with monkeypatch.context() as patched:
        patched.setattr(record, "add", interrupted)
        assert run(TAKES_OVER, kept=KEPT, moved=moved).step is Step.COULDNT_CHECK
    steps = [run(TAKES_OVER, kept=KEPT, moved=moved).step for _ in range(2)]
    assert steps == [Step.ONBOARDED, Step.ALREADY_ONBOARDED]
    assert [type(entry) for entry in record.kept].count(Onboarded) == 1
    assert landlord.asked == []


def test_rule_21_each_run_before_the_move_gives_the_same_approval_and_changes_nothing(
    run, approved, record, landlord
):
    added = list(record.kept)
    first, again = (run(TAKES_OVER, kept=KEPT) for _ in range(2))
    assert first == again
    assert first.step is Step.TO_MOVE
    assert (landlord.asked, record.kept) == ([], added)
