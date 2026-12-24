"""How the alert for an exposed secret SDS rotates ends: it's resolved once the rotation has ended
with the new value in use, whatever restarted in between, and otherwise it stays open."""

import pytest

from sds.identity_and_secrets.rotation_record import switched_at
from sds.record.errors import UnreadableEntryError

EXPOSED = "A secret SDS rotates is exposed"
FIRING, RESOLVED = "firing", "resolved"


@pytest.fixture
def told(hub):
    """The key and the status of each alert sent for an exposed secret SDS rotates, in order."""
    return lambda: [(each["key"], each["status"]) for each in hub.sent if each["title"] == EXPOSED]


def statuses(told):
    return [status for _, status in told()]


def ends(instance, work):
    instance.run_until(lambda: instance.is_finished(work))
    # The lane runs off the loop, so its reports come in a later pass.
    instance.passes.run(3)


def test_a_rotation_that_ends_with_the_new_value_in_use_resolves_its_alert_once(instance, told):
    work = instance.report().work
    instance.passes.run(2)
    assert statuses(told) == [FIRING]

    ends(instance, work)

    (key, _), last = told()
    assert last == (key, RESOLVED)


def test_a_rotation_that_ended_before_a_restart_is_resolved_after_it(instance, told, hub):
    work = instance.report().work
    instance.passes.run(2)
    [(key, _)] = told()
    for _ in range(100):
        if instance.is_finished(work):
            break
        instance.clock.later(60 * 60)
        instance.wired.orchestrator.step(work, instance.clock())
    assert instance.is_finished(work)
    assert statuses(told) == [FIRING]

    instance.start()
    instance.passes.run(4)

    assert told() == [(key, FIRING), (key, RESOLVED)]


def test_a_resolve_that_isnt_taken_is_tried_again_until_it_is(instance, told, hub):
    work = instance.report().work
    instance.passes.run(2)
    hub.raises = OSError("made-up")
    ends(instance, work)
    assert RESOLVED in statuses(told)
    hub.raises = None
    hub.sent.clear()

    instance.passes.run(3)

    assert statuses(told) == [RESOLVED]


def test_the_same_secret_exposed_again_is_raised_again(instance, told):
    ends(instance, instance.report().work)
    ends(instance, instance.report().work)

    first, _, again, _ = told()
    assert statuses(told) == [FIRING, RESOLVED, FIRING, RESOLVED]
    assert first[0] != again[0]


def test_a_rotation_that_was_closed_leaves_its_alert_open(instance, told):
    work = instance.report().work
    instance.until_stuck(work)
    assert RESOLVED not in statuses(told)
    instance.closed(work)
    instance.breaks(False)

    ends(instance, work)
    instance.start()
    instance.passes.run(3)

    assert set(statuses(told)) == {FIRING}


def test_a_rotation_closed_after_its_switch_leaves_its_alert_open(instance, told):
    work = instance.report().work
    instance.passes.run(2)
    instance.run_until(lambda: switched_at(work, instance.record.entries(work)))
    assert not instance.is_finished(work)
    instance.closed(work)

    ends(instance, work)

    assert set(statuses(told)) == {FIRING}


def test_a_rotation_that_cant_be_read_leaves_its_alert_open(instance, told, monkeypatch):
    work = instance.report().work
    instance.passes.run(2)
    entries, opening = instance.record.entries, instance.record.opening
    unread = []

    def unless_unread(read):
        def reads(asked):
            if asked in unread:
                raise UnreadableEntryError(asked, "made up")
            return read(asked)

        return reads

    monkeypatch.setattr(instance.record, "entries", unless_unread(entries))
    monkeypatch.setattr(instance.record, "opening", unless_unread(opening))
    unread.append(work)
    instance.passes.run(3)
    assert statuses(told) == [FIRING]

    unread.clear()
    ends(instance, work)
    assert statuses(told) == [FIRING, RESOLVED]
