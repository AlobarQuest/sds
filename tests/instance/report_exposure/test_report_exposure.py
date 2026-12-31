"""`sds-report-exposure`: every secret in the inventory has a response, a report made twice finds
the one that's open, and what the command says and exits with when there's none."""

from datetime import timedelta

import pytest
from sqlalchemy.exc import OperationalError

from sds.identity_and_secrets.inventory import (
    CHANGE_MANAGER_CREDENTIAL,
    INVENTORY,
    KEPT,
    MODEL_SECRET,
    RECORD_PASSWORD,
    ROTATED,
)
from sds.instance.report_exposure import COULDNT_CHECK, NOT_KNOWN, OPEN, REFUSED, WAITS
from sds.intake.exposure_report import NO_NAME, NOT_FOR_A_MEMBER, Response
from sds.intake.rotation import RotationFact, a_secret_to_rotate
from sds.members_and_directives.coverage import Unread
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import SecretToRotate, WhyRotate
from sds.orchestrator.exposures import Exposed
from sds.orchestrator.stop import Switch
from tests.instance.report_exposure.conftest import CLIENT, NOW


@pytest.mark.parametrize("secret", [each.name for each in INVENTORY])
def test_every_secret_in_the_inventory_has_a_response(report, parts, secret):
    done = report(secret)

    [entry] = parts.record.kept
    assert done.code == OPEN and done.line["work"] == entry.work
    if secret in ROTATED or secret in KEPT:
        assert done.line["response"] == Response.ROTATION.value
        assert type(entry) is SecretToRotate and entry.why is WhyRotate.EXPOSED
        assert entry.secret == KEPT.get(secret, secret)
    else:
        assert done.line["response"] == Response.NOTICE.value
        assert type(entry) is Exposed and entry.secret == secret
    assert "waits" not in done.line


@pytest.mark.parametrize("secret", [each.name for each in INVENTORY])
def test_a_secret_reported_again_finds_the_response_thats_open(report, parts, secret):
    first = report(secret)
    again = report(secret, at=NOW + timedelta(hours=1))

    assert again.code == OPEN and again.line["work"] == first.line["work"]
    assert len(parts.record.kept) == 1


def test_a_clients_secret_can_be_reported_for_one_of_its_members(report, parts):
    assert report(MODEL_SECRET, "--member", "member-1").code == OPEN

    [entry] = parts.record.kept
    assert entry.member == "member-1"


def test_a_member_who_isnt_the_clients_is_refused(report, parts):
    done = report(MODEL_SECRET, "--member", "member-made-up")

    assert done.code == REFUSED and parts.record.kept == []


def test_a_secret_no_member_has_is_refused_for_a_member(report, parts):
    done = report(RECORD_PASSWORD, "--member", "member-1")

    assert (done.code, parts.record.kept) == (REFUSED, [])
    assert NOT_FOR_A_MEMBER in done.line["reason"]


def test_a_report_that_names_no_warden_is_refused(report, parts):
    done = report(RECORD_PASSWORD, by=" ")

    assert (done.code, parts.record.kept) == (REFUSED, []) and NO_NAME in done.line["reason"]


def test_settings_that_cant_be_read_are_refused(report, parts, tmp_path):
    path = tmp_path / "empty.toml"
    path.write_text("")

    assert report(RECORD_PASSWORD, settings=path).code == REFUSED
    assert parts.record.kept == []


def test_members_that_cant_be_read_are_couldnt_check(report, parts):
    parts.members = lambda: Unread("made-up reason")

    assert report(MODEL_SECRET).code == COULDNT_CHECK
    assert parts.record.kept == []


@pytest.mark.parametrize("secret", [CHANGE_MANAGER_CREDENTIAL, MODEL_SECRET])
def test_a_record_that_cant_be_read_is_couldnt_check(report, parts, secret):
    def broken():
        raise OSError("made-up failure")

    parts.record.works = broken

    done = report(secret)
    assert done.code == COULDNT_CHECK and "made-up failure" not in done.said


def test_a_turn_that_cant_be_taken_is_couldnt_check(report, parts):
    def no_turn():
        raise OperationalError("made-up statement", {}, Exception("made-up failure"))

    parts.rotation_turn = no_turn

    done = report(RECORD_PASSWORD)
    assert (done.code, parts.record.kept) == (COULDNT_CHECK, [])
    assert "made-up" not in done.line["reason"]


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_a_report_under_the_stop_is_kept_and_says_that_the_rotation_waits(report, parts, switch):
    parts.stop.switch = switch

    rotation, notice = report(RECORD_PASSWORD), report(MODEL_SECRET)

    assert (rotation.code, notice.code) == (OPEN, OPEN) and len(parts.record.kept) == 2
    assert rotation.line["waits"] == WAITS and "waits" not in notice.line


@pytest.mark.parametrize("secret", ROTATED)
def test_an_exposure_beside_an_open_rotation_is_recorded_and_says_what_it_waits_for(
    report, parts, secret
):
    scheduled = a_secret_to_rotate(
        parts.record,
        CLIENT,
        RotationFact(
            client=CLIENT.name,
            secret=secret,
            why=WhyRotate.PAST_ITS_AGE,
            fact="past a made-up age",
            by=Actor(ActorKind.MODULE, "a made-up module"),
            at=NOW - timedelta(days=1),
        ),
    ).work

    done = report(secret)

    assert done.code == OPEN and done.line["work"] != scheduled
    assert parts.record.works() == (scheduled, done.line["work"])
    assert f"until {scheduled}" in done.line["waits"]


def test_an_exposure_whose_wait_cant_be_read_is_still_said_to_be_recorded(report, parts):
    entries = parts.record.entries

    def unread_once_recorded(work):
        if entries(work):
            raise OSError("made-up failure")
        return entries(work)

    parts.record.entries = unread_once_recorded

    done = report(RECORD_PASSWORD)
    assert done.code == OPEN and done.line["waits"] == NOT_KNOWN
    assert "made-up failure" not in done.said
