"""Rule 23, for a rotation that's interrupted and finished: no log line, alert, or entry holds
either value, and no log line or alert holds a fingerprint of one."""

from structlog.testing import capture_logs

from tests.instance.run.rotation_finishes.conftest import OLD, TEMPORARY


def test_rule_23_no_value_or_fingerprint_is_said_while_finishing(rotating, hub, record):
    with capture_logs() as logs:
        rotating.stop_before = TEMPORARY
        rotating.passes()
        rotating.restart()
        rotating.refused = {TEMPORARY}
        rotating.passes(until=lambda: len(rotating.switches()) == 3)
        first = rotating.holds
        rotating.lose_the_temporary()
        rotating.refused = set()
        rotating.restart()
        rotating.retry()
        assert rotating.passes()

    assert logs
    values = {OLD, first, rotating.main}
    assert len(values) == 3
    for value in values:
        assert value.reveal() not in repr(logs) + repr(hub.sent) + repr(record.kept)
        assert value.fingerprint.sha256 not in repr(logs) + repr(hub.sent)
