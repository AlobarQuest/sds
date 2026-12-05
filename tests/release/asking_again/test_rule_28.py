"""Rule 28 for the write's tries: the record keeps every try's call and reply, each its own entry,
and none is changed by the next."""

from sds.orchestrator.this_round import TRIES, try_name
from sds.release.stage import PUT
from tests.release.conftest import ANSWERS


def test_rule_28_every_try_keeps_its_call_and_its_reply(releasing):
    releasing.answer = ANSWERS["couldn't check"]
    flow = releasing.to_the_reply()
    kept_after_one = list(flow.record.kept)
    releasing.through_the_tries()
    assert flow.record.kept[: len(kept_after_one)] == kept_after_one
    names = [try_name(PUT, number) for number in range(1, TRIES + 1)]
    assert [called.name for called in releasing.calls()] == names
    assert [replied.name for replied in releasing.replies()] == names
