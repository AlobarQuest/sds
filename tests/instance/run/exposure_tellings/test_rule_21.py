"""Rule 21, for an exposure's tellings through the instance's runner: a telling that wasn't sent, or
was sent and not kept, is sent again on its own key, so alert-hub counts it as a repeat; and the
runner's memory of alerts holds none of them, so it doesn't grow with each one."""

import pytest

from sds.orchestrator.exposures import ToldOfExposure
from tests.instance.run.test_exposure_alerts import tellings


@pytest.fixture
def told(expose):
    """An exposure told once."""
    started = expose()
    started.run()
    return started


def test_rule_21_a_telling_whose_send_failed_is_sent_again_on_its_own_key(told, record, hub):
    first = told.keys[0]
    hub.raises = OSError("made-up refusal")
    told.a_day_later()
    failed = told.keys[1:]
    assert failed and set(failed) == {f"{first}:r1"}
    assert [each.number for each in tellings(record)] == [1]

    hub.raises = None
    told.run()

    assert told.keys[1 + len(failed) :] == [f"{first}:r1"]
    assert [each.number for each in tellings(record)] == [1, 2]


def test_rule_21_a_telling_sent_and_not_kept_is_sent_again_on_the_same_key(
    told, record, monkeypatch
):
    add = record.add

    def refuses_a_telling(entry):
        if type(entry) is ToldOfExposure:
            raise OSError("made-up")
        add(entry)

    with monkeypatch.context() as patched:
        patched.setattr(record, "add", refuses_a_telling)
        told.a_day_later()
    told.run()
    told.run()

    first = told.keys[0]
    assert told.keys == [first, f"{first}:r1", f"{first}:r1"]
    assert [each.number for each in tellings(record)] == [1, 2]


def test_rule_21_the_runners_memory_of_alerts_holds_no_telling(told):
    for _ in range(3):
        told.a_day_later()

    assert len(told.keys) == 4
    assert set(told.wired.sender._kept).isdisjoint(told.keys)
