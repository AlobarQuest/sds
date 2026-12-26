"""The client sets, changes, removes, and sets again a directive and a version limit, through the
real pages, the instance's real paths, and a member's record on PostgreSQL. Each change is one more
entry beside every earlier one, and Decide and Propose then do what the newest says."""

import pytest

from sds.change_manager.directive_text import DIRECTIVE_TEXT
from sds.instance.web.wire import ANSWER, BELOW, DIRECTIVE, REMOVE, SET, VERSION_LIMIT
from sds.members_and_directives.on_the_record import MembersOnTheRecord
from sds.orchestrator.kind_of_work import Approval
from sds.record.member_parts import (
    Change,
    DirectiveChanged,
    DirectiveSet,
    VersionLimitChanged,
    VersionLimitSet,
)
from sds.record.onboardings import Onboardings
from sds.record.postgres_record import PostgresMemberList
from sds.record.samples import CLIENT, NOON
from tests.change_manager.directives.conftest import KIND, recorded
from tests.instance.web.parts.conftest import THE_CLIENT
from tests.members_and_directives.changes_in_force.conftest import (
    THE_NAME,
    new_database,
    onboard,
    server,
)
from tests.members_and_directives.changes_in_force.test_rule_1 import THE_CLIENT_IS_ASKED, decided
from tests.members_and_directives.changes_in_force.test_version_limits_at_propose import (
    GOES_ON,
    THE_LIMIT,
    proposed,
)
from tests.members_and_directives.on_the_record.conftest import never_deployed
from tests.orchestrator.propose.fact.conftest import NAME, THE_MEMBER

__all__ = ["new_database", "server"]


@pytest.fixture
def database(new_database):
    return new_database().in_service()


@pytest.fixture
def member_record(database):
    record = database.member_record()
    onboard(record, THE_NAME)
    return record


@pytest.fixture
def listed(database):
    return PostgresMemberList(database.engine("running"))


@pytest.fixture
def onboardings(member_record, listed):
    return Onboardings(THE_NAME.client, member_record, listed)


@pytest.fixture
def reads(member_record, listed):
    return MembersOnTheRecord(member_record, listed, THE_MEMBER.client, never_deployed)


def test_a_directive_is_set_removed_and_set_again(browser, member_record, reads):
    before = member_record.entries(THE_NAME)
    said = DIRECTIVE_TEXT[KIND]
    assert f"{said}: Off. Times changed: 0." in browser.page().text
    assert decided(reads) == THE_CLIENT_IS_ASKED
    for number, (answer, shown, then) in enumerate(
        (
            (SET, "On", Approval.A_DIRECTIVE),
            (REMOVE, "Off", THE_CLIENT_IS_ASKED),
            (SET, "On", Approval.A_DIRECTIVE),
        ),
        start=1,
    ):
        assert recorded(browser.post(browser.fields(**{DIRECTIVE: KIND, ANSWER: answer})))
        assert f"{said}: {shown}. Times changed: {number}." in browser.page().text
        assert decided(reads) == then

    assert member_record.entries(THE_NAME) == (
        *before,
        *(
            DirectiveChanged(
                member=THE_NAME, kind=KIND, number=number, on=on, by=THE_CLIENT, at=NOON
            )
            for number, on in enumerate((True, False, True), start=1)
        ),
    )


def test_a_version_limit_is_set_changed_removed_and_set_again(browser, member_record, reads):
    before = member_record.entries(THE_NAME)
    assert "No version limit has been set." in browser.page().text
    assert proposed(reads) == GOES_ON
    for number, (below, shown, then) in enumerate(
        (
            ("8.0.0", "stays below 8.0.0", THE_LIMIT),
            ("9.0.0", "stays below 9.0.0", GOES_ON),
            (None, "has no version limit now", GOES_ON),
            ("8.0.0", "stays below 8.0.0", THE_LIMIT),
        ),
        start=1,
    ):
        typed = {VERSION_LIMIT: NAME}
        typed |= {ANSWER: REMOVE} if below is None else {ANSWER: SET, BELOW: below}
        if number > 1:
            typed["changes"] = str(number - 1)
        assert recorded(browser.post(browser.fields(**typed)))
        page = browser.page().text
        assert f"{NAME} {shown}" in page
        assert f"Times changed: {number}." in page
        assert proposed(reads) == then

    assert member_record.entries(THE_NAME) == (
        *before,
        *(
            VersionLimitChanged(
                member=THE_NAME, dependency=NAME, number=number, below=below, by=THE_CLIENT, at=NOON
            )
            for number, below in enumerate(("8.0.0", "9.0.0", None, "8.0.0"), start=1)
        ),
    )


def test_ones_set_before_there_were_changes_are_shown_and_removed(browser, member_record, reads):
    member_record.add(DirectiveSet(member=THE_NAME, kind=KIND, by=CLIENT, at=NOON))
    member_record.add(
        VersionLimitSet(member=THE_NAME, dependency=NAME, below="8.0.0", by=CLIENT, at=NOON)
    )
    assert (decided(reads), proposed(reads)) == (Approval.A_DIRECTIVE, THE_LIMIT)

    for named in ({DIRECTIVE: KIND}, {VERSION_LIMIT: NAME}):
        assert recorded(browser.post(browser.fields(**named, **{ANSWER: REMOVE})))

    assert (decided(reads), proposed(reads)) == (THE_CLIENT_IS_ASKED, GOES_ON)
    changes = [each for each in member_record.entries(THE_NAME) if isinstance(each, Change)]
    assert [each.number for each in changes] == [2, 2]
