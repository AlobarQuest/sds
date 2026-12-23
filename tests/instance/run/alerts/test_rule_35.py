"""Rule 35, for the alerts: a stop that's missing or can't be read is alerted and still stops all
acting, and the lanes that only alert keep running under any stop."""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.identity_and_secrets.secret_ages import Changed, ChangedAnswer
from sds.instance.runner_alerts import RunnerAlert
from sds.instance.wardens_stop import StopFile
from sds.instance.wiring import wire
from sds.orchestrator.stop import Switch
from tests.instance.run.alerts.conftest import titled
from tests.instance.run.conftest import CREDENTIAL, FreshAges, changed
from tests.instance.run.test_exposure_alerts import exposed, tellings

UNREADABLE = "The Warden's stop is missing or can't be read"


class OldAges(FreshAges):
    """Every secret of the client's changed two years ago."""

    def __init__(self, clock):
        self.clock = clock

    def changed_at(self, name):
        return ChangedAnswer(name, Changed.AT, at=self.clock() - timedelta(days=730))


@pytest.fixture
def on_a_file(settings, outside, clock):
    def wired_on(path):
        parts = changed(outside, stop=StopFile(path))
        return wire(settings, parts, clock=clock, credential=CREDENTIAL)

    return wired_on


@pytest.mark.parametrize("text", [None, "claer\n", ""])
def test_rule_35_a_stop_that_cant_be_read_is_alerted_and_nothing_acts(
    on_a_file, tmp_path, record, registry, passes, hub, text
):
    path = tmp_path / "stop"
    if text is not None:
        path.write_text(text)
    loop = passes(on_a_file(path))

    loop.run(2)
    assert len(titled(hub, UNREADABLE)) == 1
    assert (record.kept, registry.sent) == ([], [])

    path.write_text("clear\n")
    loop.run()
    path.unlink()
    loop.run()
    assert len(titled(hub, UNREADABLE)) == 2


def test_rule_35_a_stop_the_warden_set_isnt_alerted(on_a_file, tmp_path, passes, hub):
    path = tmp_path / "stop"
    path.write_text("stop\n")

    passes(on_a_file(path)).run()

    assert titled(hub, UNREADABLE) == []


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_a_lane_that_only_alerts_runs_under_a_stop_and_nothing_else_does(
    settings, outside, clock, stop, record, registry, landlord, passes, hub, switch
):
    stop.switch = switch
    parts = replace(outside, client_ages=OldAges(clock), ages=OldAges(clock))

    passes(wire(settings, parts, clock=clock, credential=CREDENTIAL)).run()

    assert titled(hub, RunnerAlert.CLIENTS_SECRET_PAST_ITS_AGE.title) != []
    assert (record.kept, registry.sent, landlord.sent) == ([], [], [])


def test_rule_35_a_lane_that_only_alerts_adds_nothing_to_the_record_under_a_stop(
    settings, outside, clock, stop, record, member_record, passes
):
    """Everything the lanes that only alert could tell of is due: an exposure and old secrets."""
    exposed(record, clock)
    kept, of_members = list(record.kept), list(member_record.kept)
    stop.switch = Switch.STOPPED
    wired = wire(
        settings, replace(outside, client_ages=OldAges(clock)), clock=clock, credential=CREDENTIAL
    )

    passes(wired).run()

    assert any(lane.only_alerts for lane in wired.reporters)
    assert (record.kept, member_record.kept) == (kept, of_members)


@pytest.mark.parametrize("text", ["stop\n", None], ids=["set", "can't be read"])
def test_rule_35_an_exposure_waits_out_a_stop_and_is_told_once_its_lifted(
    on_a_file, tmp_path, clock, record, passes, hub, text
):
    path = tmp_path / "stop"
    if text is not None:
        path.write_text(text)
    exposed(record, clock)
    kept = list(record.kept)
    loop = passes(on_a_file(path))

    loop.run(2)
    assert record.kept == kept
    assert titled(hub, RunnerAlert.EXPOSED_CREDENTIAL.title) == []

    path.write_text("clear\n")
    loop.run()
    assert [each.number for each in tellings(record)] == [1]
    assert len(titled(hub, RunnerAlert.EXPOSED_CREDENTIAL.title)) == 1
