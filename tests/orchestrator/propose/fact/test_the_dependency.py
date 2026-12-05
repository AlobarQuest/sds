"""The reporting module writes the dependency into the proposal version of work a fact starts
(D-123), from the three values its proposal text names, and none when the text names none."""

from dataclasses import replace

import pytest

from sds.members_and_directives.declared import Declared
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Proposed
from sds.propose.dependency import Dependency
from sds.propose.from_a_fact import NotBuilt
from sds.propose.proposal_texts import DependencyValues, ProposalTexts
from tests.orchestrator.propose.fact.conftest import KIND, TEXT, MemberReader, reported

# Made up and distinctive, so a reason that repeated one would be found.
NAME = "dep-zq31"
OLD = "7.31.4-zq"
NEW = "8.0.0-zq"
VALUE_NAMES = ("library", "from", "to")
NAMED = DependencyValues(name="library", old="from", new="to")
PREFIX = "the proposal version from the fact isn't written: "


def with_dependency(flow, names=NAMED, values=(NAME, OLD, NEW)):
    """A kind of fact with three values, reported with `values`, and a text that names `names`."""
    flow.facts = Declared("kind of fact", (replace(KIND, values=VALUE_NAMES),))
    flow.members = MemberReader(reported(values=tuple(zip(VALUE_NAMES, values, strict=True))))
    flow.texts = ProposalTexts(
        (
            replace(
                TEXT,
                restatement="Update $library.",
                what_would_change="A pin moves.",
                what_the_client_sees="$library moves.",
                dependency=names,
            ),
        )
    )


def test_the_version_holds_the_values_the_text_names(fact_flow):
    with_dependency(fact_flow)
    assert fact_flow.step().kind is StepKind.RAN
    [proposed] = fact_flow.of(Proposed)
    assert proposed.version.dependency == Dependency(name=NAME, old=OLD, new=NEW)


def test_the_values_are_read_by_the_names_the_text_gives(fact_flow):
    with_dependency(fact_flow, names=DependencyValues(name="library", old="to", new="from"))
    fact_flow.step()
    [proposed] = fact_flow.of(Proposed)
    assert proposed.version.dependency == Dependency(name=NAME, old=NEW, new=OLD)


def test_a_text_that_names_no_dependency_gives_none(fact_flow):
    assert TEXT.dependency is None
    fact_flow.step()
    [proposed] = fact_flow.of(Proposed)
    assert proposed.version.dependency is None


@pytest.mark.parametrize(
    ("names", "values"),
    [
        (DependencyValues(name="library", old="from", new="release"), (NAME, OLD, NEW)),
        (NAMED, (NAME, "v7.31.4-zq", NEW)),
        (NAMED, (NAME, OLD, "^8.0.0-zq")),
    ],
    ids=["a value missing", "an old version refused", "a new version refused"],
)
def test_values_that_dont_make_the_dependency_stop_the_work_by_name(fact_flow, names, values):
    with_dependency(fact_flow, names=names, values=values)
    step = fact_flow.step()
    reason = PREFIX + NotBuilt.DEPENDENCY_REFUSED.value
    assert (step.kind, step.reason) == (StepKind.STOPPED, reason)
    for value in (NAME, OLD, NEW, "zq", "7.31.4", "release"):
        assert value not in step.reason
    assert fact_flow.of(Proposed) == []
