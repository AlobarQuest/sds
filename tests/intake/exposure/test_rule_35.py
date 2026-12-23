"""Rule 35: the Warden's stop is asked before each entry the exposure lane adds, so one set in the
middle of a run adds nothing more."""

import pytest

from sds.orchestrator.exposures import ToldOfExposure
from sds.orchestrator.stop import Switch
from tests.intake.exposure.conftest import NOW


def tellings(record):
    return [entry for entry in record.kept if type(entry) is ToldOfExposure]


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_a_stop_set_after_one_telling_holds_the_next(
    record, report, lane, warden, stop, switch
):
    report()
    report(fact="another made-up log", member="member-1")
    add = record.add

    def add_and_stop(entry):
        add(entry)
        stop.switch = switch

    record.add = add_and_stop
    run = lane()

    assert len(run.report(NOW)) == 1
    assert (len(tellings(record)), len(warden.raised)) == (1, 1)
    assert run.looked == set()

    stop.switch = Switch.CLEAR
    assert len(run.report(NOW)) == 1
    assert len(tellings(record)) == 2


def test_rule_35_a_stop_set_while_the_alert_is_sent_keeps_no_telling(
    record, report, lane, warden, stop
):
    report()

    def stops_as_its_sent(telling):
        warden.raised.append(telling)
        stop.switch = Switch.STOPPED
        return True

    run = lane(raise_to_warden=stops_as_its_sent)

    assert run.report(NOW) == ()
    assert tellings(record) == []
    stop.switch = Switch.CLEAR
    assert [each.number for each in lane().report(NOW)] == [1]
