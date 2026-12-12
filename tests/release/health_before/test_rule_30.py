"""Rule 30 for the health read before the merge: the reply is checked before it's used. One about
another host or path, or of any other shape, is couldn't check, raised by name, and never goes on
to the write. The same holds where the record is read again for whether the app was failing."""

import pytest

from sds.modules.health import call as health
from sds.orchestrator.calls import Reply
from sds.release.calls import CouldntCheckError
from sds.release.failing_before import failing_before_the_merge
from tests.release.conftest import ANSWERS, MODULE_ACTOR, WORK
from tests.release.health_before.conftest import (
    FAILED,
    HOST,
    PATH,
    Before,
    health_call,
    health_reply,
)

NOT_ITS_OWN = {
    "another host": (health_reply(FAILED, host=f"other.{HOST}"), health.NOT_ASKED),
    "another path": (health_reply(FAILED, path=f"{PATH}/other"), health.NOT_ASKED),
    "not an object": (Reply(by=MODULE_ACTOR, data="[]"), health.NOT_AN_OBJECT),
}


@pytest.mark.parametrize(("reply", "reason"), NOT_ITS_OWN.values(), ids=NOT_ITS_OWN.keys())
def test_rule_30_a_reply_not_about_what_was_asked_is_couldnt_check(reply, reason):
    with pytest.raises(CouldntCheckError) as raised:
        Before().call(health_call(), reply).run()
    assert str(raised.value).endswith(reason)


@pytest.mark.parametrize(("reply", "reason"), NOT_ITS_OWN.values(), ids=NOT_ITS_OWN.keys())
def test_rule_30_the_record_read_again_never_takes_it_as_failed(reply, reason):
    entries = Before().call(health_call(), reply).write(ANSWERS["done"]).entries()
    assert failing_before_the_merge(entries, WORK, 1) is None
