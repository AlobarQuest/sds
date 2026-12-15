"""Rule 28 for Verify's tries: the record keeps every try's call and reply, each its own entry,
and none is changed by the next."""

from sds.orchestrator.entries import Called, Replied
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, try_name
from sds.verify.stage import FILES_READ
from tests.orchestrator.verify.asking_again.conftest import COULDNT_READ


def test_rule_28_every_try_keeps_its_call_and_its_reply(asking):
    flow = asking.flow
    asking.read = COULDNT_READ
    asking.to_the_check()
    kept_after_one = list(flow.record.kept)
    asking.through_the_tries()
    assert flow.record.kept[: len(kept_after_one)] == kept_after_one
    names = [try_name(FILES_READ, number) for number in range(1, TRIES + 1)]
    here = [entry for entry in flow.record.kept if getattr(entry, "stage", None) is Stage.VERIFY]
    files = [entry for entry in here if entry.name in names]
    assert [entry.name for entry in files if isinstance(entry, Called)] == names
    assert [entry.name for entry in files if isinstance(entry, Replied)] == names
    assert all(entry.reply.data == COULDNT_READ for entry in files if isinstance(entry, Replied))
