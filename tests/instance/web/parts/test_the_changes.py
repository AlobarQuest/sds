"""The client's change to a directive or a version limit, on `POST /answers`: what's recorded, and
each refusal, which records nothing. The instance makes the change's number from the count the page
was shown, so a choice made on an old page is never recorded, and a resend adds nothing."""

import pytest

from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.kinds_of_change import (
    DIRECTIVES_ON_OFFER,
    KINDS_OF_CHANGE,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.member_parts import (
    DirectiveChanged,
    DirectiveSet,
    VersionLimitChanged,
    VersionLimitSet,
)
from sds.record.samples import CLIENT, NOON
from tests.instance.web.client_paths.conftest import CantCheck
from tests.instance.web.parts.conftest import (
    DEPENDENCY,
    KIND,
    MEMBER,
    OTHER,
    STORED,
    THE_CLIENT,
    directive,
    limit,
    refused,
)
from tests.instance.web.wardens_read.conftest import Counts

NEW_MAJOR = TO_A_NEW_MAJOR_VERSION.name
COMMON = {"member": MEMBER, "by": CLIENT, "at": NOON}


def test_only_updates_within_a_major_version_are_on_offer():
    assert DIRECTIVES_ON_OFFER == (WITHIN_ITS_MAJOR_VERSION,)


def test_a_directive_is_set_removed_and_set_again_each_as_its_own_entry(send, member_record):
    for change in (directive(), directive("remove", 1), directive("set", 2)):
        assert send(change) == STORED
    changes = member_record.changes()
    assert [type(entry) for entry in changes] == [DirectiveChanged] * 3
    assert [(entry.kind, entry.number, entry.on) for entry in changes] == [
        (KIND, 1, True),
        (KIND, 2, False),
        (KIND, 3, True),
    ]
    assert {entry.by for entry in changes} == {THE_CLIENT}


def test_a_limit_is_set_changed_removed_and_set_again_each_as_its_own_entry(send, member_record):
    for change in (limit(), limit("9.0.0", 1), limit(None, 2), limit("8.1.0", 3)):
        assert send(change) == STORED
    changes = member_record.changes()
    assert [type(entry) for entry in changes] == [VersionLimitChanged] * 4
    assert [(entry.dependency, entry.number, entry.below) for entry in changes] == [
        (DEPENDENCY, 1, "8.0.0"),
        (DEPENDENCY, 2, "9.0.0"),
        (DEPENDENCY, 3, None),
        (DEPENDENCY, 4, "8.1.0"),
    ]


def test_each_subject_has_its_own_count(send):
    assert send(directive()) == STORED
    assert send(limit()) == STORED
    assert send(limit(version_limit="another-dep")) == STORED


def test_one_set_before_there_were_changes_is_counted(send, member_record):
    member_record.add(DirectiveSet(**COMMON, kind=KIND))
    member_record.add(VersionLimitSet(**COMMON, dependency=DEPENDENCY, below="8.0.0"))

    assert send(directive("remove", 0)) == refused("CHANGED_SINCE")
    assert send(limit(None, 0)) == refused("CHANGED_SINCE")
    assert member_record.changes() == []

    assert send(directive("remove", 1)) == STORED
    assert send(limit(None, 1)) == STORED
    assert [entry.number for entry in member_record.changes()] == [2, 2]


@pytest.mark.parametrize("body", [directive(), limit(), limit(None)], ids=["on", "set", "removed"])
def test_a_resend_by_the_same_person_is_stored_and_adds_nothing(send, member_record, body):
    assert send(body) == STORED
    assert send(body) == STORED
    assert len(member_record.changes()) == 1


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (directive(), directive("remove")),
        (limit(), limit("9.0.0")),
        (limit(), limit(None)),
    ],
    ids=["a directive", "another version", "a removal"],
)
def test_another_choice_from_a_page_shown_before_the_last_change_is_refused(
    send, member_record, first, second
):
    assert send(first) == STORED
    assert send(second) == refused("CHANGED_SINCE")
    assert len(member_record.changes()) == 1


def test_the_same_choice_by_another_person_isnt_a_resend(
    client_with_checker, send, token, member_record
):
    assert send(limit()) == STORED
    another = Actor(ActorKind.PERSON_AT_THE_CLIENT, "another-person-at-the-client")
    assert client_with_checker(Counts(token, another))(limit()) == refused("CHANGED_SINCE")
    assert len(member_record.changes()) == 1


@pytest.mark.parametrize("shown", [0, 1, 4], ids=["two before", "one before", "one ahead"])
def test_a_count_thats_neither_now_nor_a_resend_is_refused(send, member_record, shown):
    """The first choice, sent again after it was changed twice more, isn't a resend either."""
    for change in (limit(), limit("9.0.0", 1), limit("8.0.0", 2)):
        assert send(change) == STORED
    assert send(limit(changes=shown)) == refused("CHANGED_SINCE")
    assert len(member_record.changes()) == 3


def test_a_change_that_loses_the_race_is_refused(send, member_record):
    member_record.meanwhile = lambda: member_record.add(
        VersionLimitChanged(**COMMON, dependency=DEPENDENCY, number=1, below="7.0.0")
    )
    assert send(limit()) == refused("CHANGED_SINCE")
    assert [entry.below for entry in member_record.changes()] == ["7.0.0"]


def test_a_kind_thats_not_on_offer_is_only_ever_removed(send, member_record):
    offered = {kind.name for kind in DIRECTIVES_ON_OFFER}
    for kind in KINDS_OF_CHANGE:
        if kind.name not in offered:
            for answer in ("set", "remove"):
                body = directive(answer, directive=kind.name)
                assert send(body) == refused("NOT_ON_OFFER")
    assert send(directive(directive="a kind no code declares")) == refused("NOT_ON_OFFER")
    assert member_record.changes() == []

    member_record.add(DirectiveSet(**COMMON, kind=NEW_MAJOR))
    assert send(directive("set", 1, directive=NEW_MAJOR)) == refused("NOT_ON_OFFER")
    for _ in range(2):
        assert send(directive("remove", 1, directive=NEW_MAJOR)) == STORED
    assert send(directive("set", 2, directive=NEW_MAJOR)) == refused("NOT_ON_OFFER")
    [removed] = member_record.changes()
    assert (removed.kind, removed.on) == (NEW_MAJOR, False)


def test_a_member_that_isnt_the_clients_onboarded_one_is_refused(send, member_record):
    kept = list(member_record.kept)
    for change in (directive(member=OTHER.name), limit(member="member-never-heard-of")):
        assert send(change) == refused("NOT_A_MEMBER")
    assert member_record.kept == kept


@pytest.mark.parametrize("body", [directive(), limit()], ids=["a directive", "a limit"])
def test_a_record_that_cant_be_read_is_couldnt_check_and_records_nothing(send, member_record, body):
    member_record.unread = {MEMBER}
    assert send(body) == (503, {"taken": "couldn't check"})
    assert member_record.changes() == []


@pytest.fixture
def client_with_checker(client_for, headers, token):
    """Send a change to an application whose client's checker is the one given."""

    def of(checker):
        client = client_for(checker=checker)

        def sent(body):
            response = client.post("/answers", json=body, headers=headers(token))
            return response.status_code, response.json()

        return sent

    return of


def test_a_login_that_couldnt_be_checked_records_nothing(client_with_checker, member_record):
    assert client_with_checker(CantCheck())(limit()) == (503, {"taken": "couldn't check"})
    assert member_record.changes() == []


def test_a_login_thats_refused_is_refused_before_anything_else_is_looked_at(send, member_record):
    member_record.unread = {MEMBER}
    other = SecretValue("made-up-token-of-no-one")
    assert send(limit("not a version"), other) == refused("LOGIN_REFUSED")
