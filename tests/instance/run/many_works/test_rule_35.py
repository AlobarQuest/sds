"""Rule 35: the Warden's stop is asked wherever it was, however few works a pass looks at."""

from sds.orchestrator.stop import Switch


def asked_in_a_pass(runner, stop):
    asked = []
    answer = stop.ask
    stop.ask = lambda stage: asked.append(stage) or answer(stage)
    try:
        runner.one_pass()
    finally:
        stop.ask = answer
    return asked


def test_rule_35_a_pass_over_finished_works_asks_the_stop_as_one_over_none_does(
    restarted, finishes, stop
):
    # With the stop set, no lane starts work, so the two passes differ in the works alone.
    stop.switch = Switch.STOPPED
    over_none = asked_in_a_pass(restarted(), stop)
    finishes("done-a")
    assert asked_in_a_pass(restarted(), stop) == over_none
    assert len(over_none) > 1


def test_rule_35_each_open_work_asks_the_stop_in_every_pass(runner, waits_at_decide, stop):
    waits_at_decide("open-a")
    stop.switch = Switch.STOPPED
    kept = len(runner._wired.works.entries("open-a"))
    for _ in range(3):
        assert "Decide" in [stage.value for stage in asked_in_a_pass(runner, stop)]
    assert len(runner._wired.works.entries("open-a")) == kept


def test_rule_35_the_stop_is_asked_when_the_works_cant_be_read(runner, record, stop, monkeypatch):
    def unread(*given):
        raise ConnectionError("made-up")

    monkeypatch.setattr(record, "gists", unread)
    monkeypatch.setattr(record, "works", unread)
    asked = []
    monkeypatch.setattr(stop, "ask", lambda stage: asked.append(stage) or Switch.CLEAR)
    try:
        runner.one_pass()
    except ConnectionError:
        assert asked
    else:
        raise AssertionError("the pass didn't raise")
