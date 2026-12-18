"""Rule 30 and rule 16 for the migrations' runs: a run's reply is read only when the module itself
gave it, and strictly: one about another run, or not of the call's shape, raises by name with the
call module's fixed words, never the reply's."""

import pytest

from sds.identity_and_secrets import migrate_call
from sds.orchestrator.calls import Reply
from sds.orchestrator.work_name import work_name
from sds.release.calls import CouldntCheckError, NotByTheModuleError
from tests.orchestrator.conftest import START
from tests.release.after_the_merge.migrate.conftest import (
    FIRST,
    RUN_FIRST,
    SECOND,
    exited,
    headed,
    run_reply,
    run_with,
    the_run,
)
from tests.release.conftest import CLIENT, MEMBER

MARKER = "zz-run-marker"


@pytest.mark.parametrize(
    "reply",
    [
        run_reply(SECOND),
        run_reply(FIRST, commit="d" * 40),
        Reply(by=run_reply().by, data=f"not json {MARKER}", acted_on=(MEMBER,)),
        Reply(
            by=run_reply().by,
            data=migrate_call.reply(
                the_run(FIRST, work=work_name("another-work", START)), exited()
            ),
            acted_on=(MEMBER,),
        ),
    ],
)
def test_rule_30_a_reply_about_another_run_or_of_another_shape_raises_by_name(reply):
    with pytest.raises(CouldntCheckError) as raised:
        run_with(headed().reply(reply, name=RUN_FIRST))
    assert MARKER not in str(raised.value)


def test_rule_30_a_reply_a_person_gave_isnt_read():
    with pytest.raises(NotByTheModuleError):
        run_with(headed().reply(run_reply(FIRST, by=CLIENT), name=RUN_FIRST))
