"""Rule 30, the footprint's Make part at Make: what the reader gives back is checked before the
stage gets it. A part for another member, or that isn't a Make part, refuses the step. No refusal
holds the footprint's repository name, nor an error's text: it names only an error's type."""

import pytest

from sds.members_and_directives.footprint import DoesntDeploy, MakePart
from sds.orchestrator.conveyor import ANOTHER_MEMBERS_MAKE_PART, StepKind
from sds.orchestrator.stages import Stage
from tests.orchestrator.make_part.conftest import (
    MARKED,
    OTHER_CLIENTS_MEMBER,
    OTHER_MEMBER,
    THE_MEMBER,
    THE_PART,
    MakingFlow,
    Reader,
    gives,
)

WRONG = {
    "another member's part": (OTHER_MEMBER, MakePart(OTHER_MEMBER, MARKED)),
    "another client's member's part": (
        OTHER_CLIENTS_MEMBER,
        MakePart(OTHER_CLIENTS_MEMBER, MARKED),
    ),
    "the member with another member's part": (THE_MEMBER, MakePart(OTHER_MEMBER, MARKED)),
    "another member with the member's part": (OTHER_MEMBER, THE_PART),
    "a Release part": (THE_MEMBER, DoesntDeploy(THE_MEMBER)),
    "a name for the member": (THE_MEMBER.name, THE_PART),
    "a repository name alone": (THE_MEMBER, MARKED),
}


def refused_at_make(reader):
    flow = MakingFlow(reader)
    flow.run_to(Stage.MAKE)
    kept = list(flow.record.kept)
    step = flow.step()
    assert step.kind is StepKind.REFUSED
    assert flow.record.kept == kept
    assert flow.given_at(Stage.MAKE) == []
    return step


@pytest.mark.parametrize("member, part", WRONG.values(), ids=WRONG.keys())
def test_rule_30_a_make_part_that_isnt_the_members_refuses_naming_no_value(member, part):
    step = refused_at_make(Reader(gives(member, part)))
    assert step.reason == ANOTHER_MEMBERS_MAKE_PART
    assert MARKED not in step.reason


def test_rule_30_a_reader_that_raises_refuses_naming_only_the_errors_type():
    def raises(asked):
        raise LookupError(f"no footprint holds {MARKED}")

    step = refused_at_make(Reader(raises))
    assert step.reason == "the footprint Make part couldn't be read: LookupError"
    assert MARKED not in step.reason


def test_rule_30_a_reader_that_gives_back_no_pair_refuses_naming_only_the_errors_type():
    step = refused_at_make(Reader(lambda asked: THE_PART))
    assert step.reason == "the footprint Make part couldn't be read: TypeError"
