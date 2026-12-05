"""Rule 23 at Release: no error and no entry holds the write's reason or any of GitHub's words."""

import pytest

from sds.orchestrator.this_round import TRIES, try_name
from sds.release.stage import (
    PUT,
    ActedOnError,
    BrokenGuaranteeError,
    CouldntCheckError,
    NotBuiltError,
)
from tests.release.conftest import ANSWERS, MARKER, AtRelease, put_reply

RAISES = {
    "done": NotBuiltError,
    "already there": NotBuiltError,
    "refused: BRANCH_MOVED": NotBuiltError,
    "refused: CANDIDATE": BrokenGuaranteeError,
    "refused: GITHUB": NotBuiltError,
    "couldn't check": CouldntCheckError,
}
# Couldn't check is asked again, so it raises after its last try.
TRIED = {name: TRIES if name == "couldn't check" else 1 for name in ANSWERS}


@pytest.mark.parametrize("name", ANSWERS)
def test_rule_23_no_error_holds_the_writes_reason(name):
    at = AtRelease()
    for number in range(1, TRIED[name] + 1):
        at.reply(put_reply(ANSWERS[name]), name=try_name(PUT, number))
    raised = at.raised(RAISES[name])
    assert MARKER not in str(raised)


def test_rule_23_an_error_about_what_was_acted_on_names_none_of_it():
    reply = put_reply(ANSWERS["done"], acted_on=(MARKER,))
    assert MARKER not in str(AtRelease().reply(reply).raised(ActedOnError))


@pytest.mark.parametrize("name", ANSWERS)
def test_rule_23_the_record_never_holds_the_writes_reason(releasing, name):
    releasing.answer = ANSWERS[name]
    releasing.to_the_reply()
    if TRIED[name] > 1:
        releasing.through_the_tries()
    releasing.raised(RAISES[name])
    assert all(MARKER not in repr(entry) for entry in releasing.flow.record.kept)
