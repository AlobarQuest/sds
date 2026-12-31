"""Rule 24: an exposed secret is dealt with at once. A credential SDS can't rotate is raised to the
client, in Change Manager, and to the Warden at once, and again at the setting's interval until the
client marks it rotated; a credential SDS can rotate still goes to rotation work."""

from datetime import timedelta

import pytest

from sds.identity_and_secrets.inventory import WARDENS_SECRETS
from sds.intake.answers import Refusal, Taken
from sds.intake.rotation import RotationFact, a_secret_to_rotate
from sds.orchestrator.entries import SecretToRotate, WhyRotate
from sds.orchestrator.exposures import Exposed, ToldOfExposure, is_an_exposure
from sds.record.work_pages import WaitsFor
from tests.intake.exposure.conftest import (
    A_DAY,
    CANT_ROTATE,
    CLIENT,
    NOW,
    PORTFOLIO,
    ROTATES,
    STORE,
    THE_CLIENT,
)
from tests.record.reading.conftest import a_page


def test_rule_24_an_exposed_credential_sds_cant_rotate_tells_the_client_and_the_warden_at_once(
    record, report, lane, warden
):
    answer = report()

    assert answer.taken is Taken.STORED and is_an_exposure(answer.work)
    [told] = lane().report(NOW)
    assert (told.work, told.secret, told.number, told.warden) == (
        answer.work,
        CANT_ROTATE,
        1,
        True,
    )
    assert warden.raised == [told]
    clients = frozenset({WaitsFor.THE_CLIENT})
    [shown] = a_page(record, people=clients, members=PORTFOLIO).exposures
    assert shown.exposure.exposed.secret == CANT_ROTATE
    assert [each.number for each in shown.exposure.told] == [1]


def test_rule_24_it_is_raised_again_after_the_interval_and_not_before(report, lane):
    report()
    raising = lane()
    raising.report(NOW)

    assert raising.report(NOW + A_DAY - timedelta(seconds=1)) == ()
    [again] = raising.report(NOW + A_DAY)
    assert again.number == 2


def test_rule_24_an_alert_that_isnt_sent_keeps_no_telling_and_is_raised_on_the_next_run(
    report, lane, warden, exposure
):
    work = report().work
    raising = lane()
    warden.sends = False

    [unsent] = raising.report(NOW)
    assert unsent.number is None and exposure(work).told == ()
    warden.sends = True
    [told] = raising.report(NOW)
    assert told.number == 1 and len(warden.raised) == 2


def test_rule_24_nothing_is_raised_after_the_client_marks_it_rotated(report, lane, mark):
    work = report().work
    raising = lane()
    raising.report(NOW)
    mark(work)

    assert raising.report(NOW + 10 * A_DAY) == ()


def test_rule_24_the_warden_isnt_told_when_the_setting_says_no(report, lane, warden):
    report()
    report(fact="another made-up log", member="member-1")

    first, second = lane(tells_the_warden=False).report(NOW)
    assert (first.warden, second.warden) == (False, False)
    assert warden.raised == []


@pytest.mark.parametrize("secret", WARDENS_SECRETS)
def test_rule_24_the_warden_is_told_of_a_secret_only_they_can_rotate_each_day_whatever_the_setting(
    report, lane, warden, secret
):
    report(secret=secret)
    raising = lane(tells_the_warden=False)

    for number in (1, 2, 3):
        [told] = raising.report(NOW + (number - 1) * A_DAY)
        assert (told.secret, told.number, told.warden) == (secret, number, True)
    assert len(warden.raised) == 3


def test_rule_24_a_member_named_in_the_setting_is_raised_to_the_client_alone(record, report, lane):
    report(member="member-1")
    report(fact="another made-up log", member="member-2")

    told = lane(warden_not_told_for=frozenset({"member-1"})).report(NOW)
    assert {each.member: each.warden for each in told} == {"member-1": False, "member-2": True}
    tellings = [entry for entry in record.kept if type(entry) is ToldOfExposure]
    kept = sorted((each.work, each.warden) for each in tellings)
    assert kept == sorted((each.work, each.warden) for each in told)


def test_rule_24_a_members_own_interval_is_used_in_place_of_the_instances(report, lane):
    report(member="member-1")
    raising = lane(every_for={"member-1": timedelta(hours=1)})
    raising.report(NOW)

    [again] = raising.report(NOW + timedelta(hours=1))
    assert again.number == 2


def test_rule_24_a_credential_sds_can_rotate_still_goes_to_rotation_work(record, report):
    assert report(secret=ROTATES).refusal is Refusal.NOT_WHOLE
    fact = RotationFact(
        client=CLIENT, secret=ROTATES, why=WhyRotate.EXPOSED, fact="found", by=STORE, at=NOW
    )
    answer = a_secret_to_rotate(record, THE_CLIENT, fact)

    assert answer.taken is Taken.STORED and not is_an_exposure(answer.work)
    [first] = record.entries(answer.work)
    assert type(first) is SecretToRotate
    assert not [entry for entry in record.kept if type(entry) is Exposed]


def test_rule_24_it_says_it_looked_only_once_it_looked_at_every_notice(lane, record):
    run = lane()
    run.report(NOW)
    assert run.looked == {None}

    def cant_be_listed():
        raise OSError("zz")

    record.works = cant_be_listed
    with pytest.raises(OSError):
        run.report(NOW)
    assert run.looked == set()
