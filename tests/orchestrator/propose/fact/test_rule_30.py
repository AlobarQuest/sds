"""Rule 30 for work a fact starts, at Propose: where the member's record disagrees with itself or
with the declarations, the work stops by a reason in fixed words, and no proposal version is
stored. No reason repeats a value or filled text. Version limits read for another member, or that
can't be checked, are refused by a fixed reason, and nothing is kept."""

from dataclasses import replace

import pytest

from sds.intake.kinds_of_fact import KindOfFact
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.people import Member
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Proposed, Stopped
from sds.propose.dependency import NO_NEW_VERSION
from sds.propose.from_a_fact import NotBuilt
from sds.propose.proposal_texts import AdvisoryValues, DependencyValues, ProposalTexts
from sds.propose.proposal_version import CONTENT_BYTES
from sds.propose.what_it_may_touch import ItemKind
from sds.record.member_entries import MemberName
from tests.orchestrator.propose.fact.conftest import (
    CHANGE,
    CLIENT,
    KIND,
    KIND_OF_FACT,
    MEMBER,
    NAME,
    OLD,
    TEXT,
    THE_MEMBER,
    LimitsReader,
    MemberReader,
    below,
    reported,
    secret_shaped,
    with_dependency,
)

# Built at run time, so no file holds a secret's shape. It has no shape the screen knows either, so
# a reason that held it would be kept whole, and the test would find it.
PLAIN = "-".join(("distinct", "value", "7d1f"))
PREFIX = "the proposal version from the fact isn't written: "


def raises(values):
    raise RuntimeError(values["library"])


def the_reader(*kept):
    return lambda flow: setattr(flow, "members", MemberReader(*kept))


def the_texts(**changed):
    return lambda flow: setattr(flow, "texts", ProposalTexts((replace(TEXT, **changed),)))


CASES = {
    NotBuilt.NO_REPORT: the_reader(reported(fact="another fact")),
    NotBuilt.REPORTED_TWICE: the_reader(reported(), reported(happened="said again, otherwise")),
    NotBuilt.NO_KIND_OF_FACT: the_reader(reported(kind=None, values=())),
    NotBuilt.KIND_NOT_DECLARED: the_reader(reported(kind="an undeclared kind of fact")),
    NotBuilt.NOT_ITS_VALUES: the_reader(reported(values=(("library", "fastjson"),))),
    NotBuilt.NO_TEXT: the_texts(change="another kind of change"),
    NotBuilt.A_PLACE_WITH_NO_VALUE: the_texts(restatement="Update $library to $release."),
    NotBuilt.MAY_TOUCH_RAISED: the_texts(may_touch=raises),
    NotBuilt.MAY_TOUCH_REFUSED: the_texts(
        may_touch=lambda values: ((ItemKind.FILE_PATH, f"{values['library']}/"),)
    ),
    # Declared text that fills to more than a proposal version's content holds.
    NotBuilt.VERSION_REFUSED: the_texts(restatement="$library " * (CONTENT_BYTES // 8)),
    # A declaration that names a value the kind of fact doesn't have.
    NotBuilt.DEPENDENCY_REFUSED: the_texts(
        dependency=DependencyValues(name="library", old="version", new="release")
    ),
    # No published version to move to, as for a known vulnerability with no fix (house rule 7).
    NotBuilt.NO_NEW_VERSION: lambda flow: with_dependency(flow, values=(NAME, OLD, NO_NEW_VERSION)),
    # The library's name isn't a range the advisory reads.
    NotBuilt.ADVISORY_REFUSED: the_texts(
        advisory=AdvisoryValues(ids="version", vulnerable="library")
    ),
}


def with_values(flow, value):
    flow.members = MemberReader(reported(values=(("library", value), ("version", "2.4.1"))))


@pytest.mark.parametrize("case", list(NotBuilt), ids=lambda case: case.name)
def test_rule_30_each_disagreement_stops_the_work_by_name(fact_flow, case):
    CASES[case](fact_flow)
    step = fact_flow.step()
    assert (step.kind, step.reason) == (StepKind.STOPPED, PREFIX + case.value)
    [stopped] = fact_flow.of(Stopped)
    assert stopped.reason == PREFIX + case.value
    assert fact_flow.of(Proposed) == []


@pytest.mark.parametrize("value", ["plain", "secret-shaped"])
@pytest.mark.parametrize(
    "case",
    [
        NotBuilt.A_PLACE_WITH_NO_VALUE,
        NotBuilt.MAY_TOUCH_RAISED,
        NotBuilt.MAY_TOUCH_REFUSED,
        NotBuilt.VERSION_REFUSED,
    ],
    ids=lambda case: case.name,
)
def test_rule_30_no_reason_repeats_a_value_or_filled_text(fact_flow, case, value):
    held = PLAIN if value == "plain" else secret_shaped()
    CASES[case](fact_flow)
    with_values(fact_flow, held)
    step = fact_flow.step()
    # The exact reason: a reason that held a secret's shape would be swapped for another.
    assert step.reason == PREFIX + case.value
    assert held not in step.reason
    assert fact_flow.of(Proposed) == []


def test_rule_30_the_kind_of_fact_is_the_reports_not_a_guess(fact_flow):
    renamed = KindOfFact(name="another kind of fact", values=KIND.values, rule=KIND.rule)
    fact_flow.facts = Declared("kind of fact", (renamed,))
    step = fact_flow.step()
    assert step.reason == PREFIX + NotBuilt.KIND_NOT_DECLARED.value
    assert KIND_OF_FACT not in step.reason


class EveryMember(MemberReader):
    """A reader that gives back entries about every member, whichever it's asked for."""

    def entries(self, member):
        return tuple(self.kept)


def test_rule_30_a_report_about_another_member_is_not_the_fact_s(fact_flow):
    fact_flow.members = EveryMember(reported(member=MemberName(client=CLIENT, name="member-2")))
    assert fact_flow.step().reason == PREFIX + NotBuilt.NO_REPORT.value


def test_rule_30_the_work_s_kind_of_change_picks_the_text(fact_flow):
    assert TEXT.change == CHANGE
    fact_flow.texts = ProposalTexts((replace(TEXT, change="another kind of change"),))
    assert fact_flow.step().reason == PREFIX + NotBuilt.NO_TEXT.value


@pytest.mark.parametrize(
    "listed",
    [None, [], (), "pyproject.toml", ("pyproject.toml",), ((ItemKind.FILE_PATH, None),), ({},)],
    ids=["none", "a list", "empty", "a text", "texts", "no item", "a dict"],
)
def test_rule_30_a_list_of_any_wrong_shape_stops_the_work_by_name(fact_flow, listed):
    the_texts(may_touch=lambda values: listed)(fact_flow)
    step = fact_flow.step()
    assert step.reason == PREFIX + NotBuilt.MAY_TOUCH_REFUSED.value
    assert fact_flow.of(Proposed) == []


ANOTHER_MEMBER = Member("member-2", THE_MEMBER.client)
NOT_CHECKED = {
    "the reader gives another member": (
        lambda: LimitsReader(member=ANOTHER_MEMBER),
        "the version limits read are for another member",
    ),
    "the reader gives no member": (
        lambda: LimitsReader(member=MEMBER),
        "the version limits read are for another member",
    ),
    "a limit for another member": (
        lambda: LimitsReader(below("9.0.0", member=ANOTHER_MEMBER)),
        "the version limits couldn't be checked",
    ),
    "a limit that isn't a limit": (
        lambda: LimitsReader((NAME, "9.0.0")),
        "the version limits couldn't be checked",
    ),
}


@pytest.mark.parametrize(("reader", "reason"), NOT_CHECKED.values(), ids=NOT_CHECKED)
def test_rule_30_limits_that_can_t_be_checked_are_refused_by_name_and_nothing_is_kept(
    fact_flow, reader, reason
):
    with_dependency(fact_flow)
    fact_flow.version_limits = reader()
    kept = list(fact_flow.record.kept)
    step = fact_flow.step()
    assert (step.kind, step.reason) == (StepKind.REFUSED, reason)
    assert fact_flow.record.kept == kept


class GivesBackOne(LimitsReader):
    def limits(self, member):
        return THE_MEMBER


def test_rule_30_a_reader_that_gives_back_the_wrong_shape_is_refused_by_its_type(fact_flow):
    with_dependency(fact_flow)
    fact_flow.version_limits = GivesBackOne()
    step = fact_flow.step()
    assert (step.kind, step.reason) == (
        StepKind.REFUSED,
        "the version limits couldn't be read: TypeError",
    )
    assert fact_flow.of(Proposed) == []
