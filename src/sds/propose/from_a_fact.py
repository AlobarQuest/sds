"""The proposal version of work a fact starts, as the reporting module writes it (D-120).

No model writes it, and no size check counts it. Its restatement, what would change, and what the
client will see are the declared text for the fact's kind of fact and the work's kind of change,
filled with the fact's values. What it may touch is listed from those values by the declared
function. Its kind is the one the work's `Happened` names, never the rule's answer run again, so the
work keeps the kind that started it. Its dependency is built from the three values the text names
for it, and is none when the text names none (D-123). When the new version's value is
`NO_NEW_VERSION`, no published version is the one to move to, and nothing is built (house rule 7).
Its advisory is built from the two values the text names for it, and is none when the text names
none.

Where the record disagrees with itself or with the declarations, nothing is built: the answer is a
reason by name, in fixed words that repeat no value and no filled text (rules 23 and 30).
"""

from collections.abc import Mapping, Sequence
from enum import Enum
from types import MappingProxyType

from sds.intake.kinds_of_fact import KindOfFact
from sds.members_and_directives.declared import Declared
from sds.orchestrator.entries import Entry, Happened
from sds.propose.advisory import Advisory
from sds.propose.dependency import NO_NEW_VERSION, Dependency
from sds.propose.proposal_texts import (
    IDS_SPLIT,
    AdvisoryValues,
    DependencyValues,
    ProposalText,
    ProposalTexts,
)
from sds.propose.proposal_version import ProposalVersion
from sds.propose.what_it_may_touch import WhatItMayTouch
from sds.record.member_entries import MemberEntry, MemberName, Reported


class NotBuilt(Enum):
    NO_REPORT = "the member's record holds no report of the fact"
    REPORTED_TWICE = "the member's record holds more than one report of the fact"
    NO_KIND_OF_FACT = "the fact's report holds no kind of fact"
    KIND_NOT_DECLARED = "the fact's kind of fact isn't declared"
    NOT_ITS_VALUES = "the fact's values aren't the ones its kind of fact names"
    NO_TEXT = "no text is declared for the fact's kind of fact and the work's kind of change"
    A_PLACE_WITH_NO_VALUE = "a place in the declared text has no value"
    MAY_TOUCH_RAISED = "the function for what it may touch raised"
    MAY_TOUCH_REFUSED = "what it may touch, as listed from the fact's values, is refused"
    VERSION_REFUSED = "the filled text doesn't make a proposal version"
    DEPENDENCY_REFUSED = "the fact's values that the text names don't make a dependency"
    NO_NEW_VERSION = "no published version fixes what the fact reports"
    ADVISORY_REFUSED = "the fact's values that the text names don't make an advisory"


def happened_of(entries: Sequence[Entry]) -> Happened | None:
    """The work's first entry, when a reported fact started the work."""
    first = entries[0] if entries else None
    return first if type(first) is Happened else None


def member_of(happened: Happened) -> MemberName:
    return MemberName(client=happened.client, name=happened.member)


def version_from_a_fact(
    happened: Happened,
    about_the_member: Sequence[MemberEntry],
    facts: Declared[KindOfFact],
    texts: ProposalTexts,
) -> ProposalVersion | NotBuilt:
    """`about_the_member` is what the member's record holds; the fact's report is found in it."""
    report = _report_of(happened, about_the_member)
    if isinstance(report, NotBuilt):
        return report
    text = _text_for(happened, report, facts, texts)
    if isinstance(text, NotBuilt):
        return text
    return _filled(happened, report, text)


def _report_of(happened: Happened, about_the_member: Sequence[MemberEntry]) -> Reported | NotBuilt:
    member = member_of(happened)
    reports = [
        entry
        for entry in about_the_member
        if type(entry) is Reported and entry.member == member and entry.fact == happened.fact
    ]
    if not reports:
        return NotBuilt.NO_REPORT
    if len(reports) > 1:
        return NotBuilt.REPORTED_TWICE
    return reports[0]


def _text_for(
    happened: Happened, report: Reported, facts: Declared[KindOfFact], texts: ProposalTexts
) -> ProposalText | NotBuilt:
    """The text declared for the report's kind of fact and the work's kind of change."""
    if report.kind is None:
        return NotBuilt.NO_KIND_OF_FACT
    try:
        kind = facts.named(report.kind)
    except ValueError:
        # Not swallowed: the answer is a reason by name. `named`'s message repeats the kind.
        return NotBuilt.KIND_NOT_DECLARED
    if sorted(name for name, _ in report.values) != sorted(kind.values):
        return NotBuilt.NOT_ITS_VALUES
    text = texts.for_pair(kind.name, happened.kind)
    return NotBuilt.NO_TEXT if text is None else text


def _filled(happened: Happened, report: Reported, text: ProposalText) -> ProposalVersion | NotBuilt:
    values = MappingProxyType(dict(report.values))
    try:
        filled = text.filled(values)
    except KeyError:
        # Not swallowed: the answer is a reason by name. The error repeats the place's name.
        return NotBuilt.A_PLACE_WITH_NO_VALUE
    try:
        listed = text.may_touch(values)
    except Exception:
        # Not swallowed: the answer is a reason by name. The error's text can repeat a value.
        return NotBuilt.MAY_TOUCH_RAISED
    try:
        may_touch = WhatItMayTouch(items=listed)
    except ValueError:
        # Not swallowed: the answer is a reason by name. No refusal there repeats an entry.
        return NotBuilt.MAY_TOUCH_REFUSED
    dependency = _dependency_of(text.dependency, values)
    if isinstance(dependency, NotBuilt):
        return dependency
    advisory = _advisory_of(text.advisory, values)
    if isinstance(advisory, NotBuilt):
        return advisory
    try:
        return ProposalVersion(
            restatement=filled["restatement"],
            what_would_change=filled["what_would_change"],
            what_the_client_sees=filled["what_the_client_sees"],
            may_touch=may_touch,
            client=happened.client,
            member=happened.member,
            kind=happened.kind,
            dependency=dependency,
            advisory=advisory,
        )
    except ValueError:
        # Not swallowed: the answer is a reason by name, holding none of the filled text.
        return NotBuilt.VERSION_REFUSED


def _dependency_of(
    names: DependencyValues | None, values: Mapping[str, str]
) -> Dependency | None | NotBuilt:
    if names is None:
        return None
    if values.get(names.new) == NO_NEW_VERSION:
        return NotBuilt.NO_NEW_VERSION
    try:
        return Dependency(name=values[names.name], old=values[names.old], new=values[names.new])
    except (KeyError, ValueError):
        # Not swallowed: the answer is a reason by name. A missing value's error repeats its name,
        # and nothing here repeats a value.
        return NotBuilt.DEPENDENCY_REFUSED


def _advisory_of(
    names: AdvisoryValues | None, values: Mapping[str, str]
) -> Advisory | None | NotBuilt:
    if names is None:
        return None
    try:
        ids = tuple(values[names.ids].split(IDS_SPLIT))
        return Advisory(ids=ids, vulnerable=values[names.vulnerable])
    except (KeyError, ValueError):
        # Not swallowed: the answer is a reason by name. Nothing here repeats a value.
        return NotBuilt.ADVISORY_REFUSED
