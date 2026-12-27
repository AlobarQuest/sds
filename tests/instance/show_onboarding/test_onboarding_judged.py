"""Where a member's onboarding stands, by its record: each part as the onboarding goes on, what
needs nothing, and what's never said to be done."""

from dataclasses import replace

import pytest

from sds.checks.result import Answer as CheckAnswer
from sds.instance.onboarding_steps import Part, Taking
from sds.members_and_directives.kinds_of_change import BACKUP
from sds.members_and_directives.readiness import (
    AddedBy,
    FeatureReadiness,
    Missing,
    ReadyFor,
    Unread,
)
from sds.orchestrator.entries import Answer, Outcome
from sds.orchestrator.stop import Switch
from sds.record.errors import UnreadableEntryError
from sds.record.member_entries import MemberName
from sds.record.member_parts import HouseRuleSwitched, HowOnboarded
from sds.record.samples import NOON, WARDEN, onboarded
from tests.instance.show_onboarding.conftest import DATABASE, LACKED, lacks, onboard

ANOTHER = MemberName(client="client-a", name="member-2")
NOT_DONE, NOTHING, COULDNT = "not done", "nothing needed", "couldn't check"
PARTS = [each.value for each in Part]


def stand(member, *parts):
    """How the parts after the instance's stand."""
    stands = member.stands()
    assert stands["instance"] == "done"
    return [stands[each] for each in parts or PARTS[1:]]


def test_each_part_is_done_as_the_onboarding_goes_on(member):
    assert stand(member) == [NOT_DONE] * 6
    assert "sds-onboard" in member.why(Part.REPORT)
    member.proposes()
    assert stand(member) == ["done", "done"] + [NOT_DONE] * 4
    member.answers()
    assert stand(member) == ["done"] * 3 + [NOT_DONE] * 3
    member.comes_in_force()
    assert stand(member) == ["done"] * 4 + [NOT_DONE] * 2
    member.is_backed_up()
    assert stand(member) == ["done"] * 5 + [NOT_DONE]
    member.is_updated()
    assert stand(member) == ["done"] * 6
    assert (member.shown().databases, member.shown().taking) == ((DATABASE,), None)


def test_what_the_app_lacks_is_named_until_the_client_approves_without_it(member):
    member.proposes(lacks(ReadyFor.UPDATE))
    assert stand(member, "what the app must add") == [NOT_DONE]
    assert LACKED in member.why(Part.ADDITIONS)
    member.answers()
    assert stand(member, "what the app must add") == ["done"]
    assert f"going on without: {LACKED}" in member.why(Part.ADDITIONS)


def test_what_the_report_couldnt_read_is_couldnt_check(member):
    unread = (Unread("the default branch's protection", "GitHub answered 502"),)
    member.proposes(FeatureReadiness(ReadyFor.UPDATE, CheckAnswer.COULDNT_CHECK, unread=unread))
    assert stand(member, "what the app must add") == [COULDNT]
    assert "protection" in member.why(Part.ADDITIONS)


def test_a_refused_onboarding_is_not_done(member):
    member.proposes()
    member.answers(Answer.REFUSE)
    assert stand(member, "client's approval", "onboarded") == [NOT_DONE] * 2
    assert "refused" in member.why(Part.APPROVAL)


def test_a_correction_waits_for_its_answer_and_a_refused_one_changes_nothing(member):
    onboard(member)
    member.proposes(lacks(ReadyFor.UPDATE), replaces=member.proposed.fingerprint)
    assert stand(member, "client's approval", "onboarded") == [NOT_DONE] * 2
    member.answers(Answer.REFUSE)
    assert stand(member, "client's approval", "onboarded") == ["done"] * 2


def test_a_takeover_is_shown_once_the_client_approved_it(taken):
    taken.proposes()
    assert taken.shown().taking is None
    taken.answers()
    expected = Taking(
        "app-uuid-1", {DATABASE: "database-uuid-1"}, taken.proposed.fingerprint.sha256
    )
    assert taken.shown().taking == expected
    taken.comes_in_force()
    assert taken.shown().taking == expected


def test_a_member_with_no_database_needs_no_backup(member):
    member.proposes(FeatureReadiness(ReadyFor.BACKUPS, CheckAnswer.PASSED), databases=())
    assert stand(member, "first backup") == [NOTHING]
    member.answers()
    member.comes_in_force()
    assert stand(member, "first backup") == [NOTHING]


@pytest.mark.parametrize(
    ("feature", "part"), [(ReadyFor.UPDATE, "first update"), (ReadyFor.BACKUPS, "first backup")]
)
def test_a_feature_thats_off_needs_nothing(member, feature, part):
    item = f"the database {DATABASE}, which exists: taking it over is the Warden's decision (D-174)"
    member.proposes(lacks(feature, item if feature is ReadyFor.BACKUPS else LACKED))
    member.answers()
    member.comes_in_force()
    assert stand(member, part) == [NOTHING]
    assert f"{feature.value} is off" in member.why(Part(part))


@pytest.mark.parametrize("by", ["the settings", "the Warden's switch"])
def test_backups_turned_off_by_house_rule_5_need_nothing(member, by):
    onboard(member)
    if by == "the settings":
        member.not_backed_up = (member.name.name,)
    else:
        member.member_record.add(
            HouseRuleSwitched(
                member=member.name, by=WARDEN, at=NOON, rule=5, on=False, number=1, reason="made up"
            )
        )
    assert stand(member, "first backup") == [NOTHING]
    assert member.shown().databases == ()


def test_a_member_onboarded_by_hand_was_never_asked(member):
    entry = replace(onboarded(member.name), how=HowOnboarded.BY_HAND, features=())
    # As the record holds one from before there were proposals.
    member.member_record.kept.append(entry)
    parts = ("readiness report", "what the app must add", "client's approval", "onboarded")
    assert stand(member, *parts) == [NOTHING] * 3 + ["done"]


@pytest.mark.parametrize("changed", [{"release": Outcome.FAILED}, {"member": ANOTHER}])
def test_a_backup_or_an_update_that_failed_or_is_anothers_isnt_done(member, changed):
    onboard(member)
    member.is_backed_up(**changed)
    member.is_updated(**changed)
    assert stand(member, "first backup", "first update") == [NOT_DONE] * 2


def test_an_update_that_was_rolled_back_isnt_done(member):
    onboard(member)
    member.is_updated(held=True)
    assert stand(member, "first update") == [NOT_DONE]


def unread(member, monkeypatch, work, its_opening=True):
    """The work can't be read from now on, and nor can its opening, unless `its_opening`."""
    entries, opening = member.record.entries, member.record.opening

    def raises(read, allowed):
        def reads(asked):
            if asked == work and not allowed:
                raise UnreadableEntryError("zz-a-row-said")
            return read(asked)

        return reads

    monkeypatch.setattr(member.record, "entries", raises(entries, False))
    monkeypatch.setattr(member.record, "opening", raises(opening, its_opening))


@pytest.mark.parametrize("its_opening", [True, False])
def test_a_work_that_cant_be_read_is_never_done_or_not_done(member, monkeypatch, its_opening):
    onboard(member)
    member.is_backed_up()
    unread(member, monkeypatch, "backup-1", its_opening)
    assert stand(member, "first backup", "first update") == [COULDNT] * 2
    assert "zz" not in member.why(Part.BACKUP)


def test_another_members_unread_work_holds_nothing_back(member, monkeypatch):
    onboard(member)
    member.is_backed_up(member=ANOTHER)
    unread(member, monkeypatch, "backup-1")
    assert stand(member, "first backup", "first update") == [NOT_DONE] * 2


def test_a_good_backup_is_done_beside_a_work_that_cant_be_read(member, monkeypatch):
    onboard(member)
    member.is_backed_up()
    member.adds("backup-2", BACKUP)
    unread(member, monkeypatch, "backup-2")
    assert stand(member, "first backup") == ["done"]


def raises(*_):
    raise ConnectionError("zz-made-up-address")


def test_a_members_record_that_cant_be_read_is_couldnt_check_for_all_that_rests_on_it(
    member, monkeypatch
):
    onboard(member)
    monkeypatch.setattr(member.member_record, "entries", raises)
    assert stand(member) == [COULDNT] * 6
    assert "zz" not in member.why(Part.REPORT)


def test_a_record_of_work_that_cant_be_read_is_couldnt_check_for_the_backup_and_the_update(
    member, monkeypatch
):
    onboard(member)
    monkeypatch.setattr(member.record, "gists", raises)
    assert stand(member) == ["done"] * 4 + [COULDNT] * 2


@pytest.mark.parametrize(
    ("switch", "stands"), [(Switch.STOPPED, NOT_DONE), (Switch.UNREADABLE, COULDNT)]
)
def test_a_stop_that_isnt_clear_is_never_done(member, switch, stands):
    member.switch = switch
    assert member.stands()["instance"] == stands


def test_an_item_onboarding_adds_isnt_the_apps_to_add(member):
    member.proposes()
    added_by = {item.added_by for _, item in member.proposed.missing}
    assert added_by == {AddedBy.ONBOARDING}
    assert Missing(LACKED, AddedBy.OUTSIDE_SDS) not in dict(member.proposed.missing).values()
    assert stand(member, "what the app must add") == ["done"]
