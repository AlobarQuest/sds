"""Rule 27 for the migrations' runs: each run is of the commit the write put live, the candidate's,
the one Verify checked, never the later commit the write's reply names."""

from sds.identity_and_secrets import migrate_call
from sds.release.deploy import HEAD
from tests.release.after_the_merge.deploys.conftest import head_reply
from tests.release.after_the_merge.migrate.conftest import STATEMENT, run_with
from tests.release.conftest import ANSWERS, COMMIT, TIP, AtRelease, candidate, put_reply


def test_rule_27_the_run_is_of_the_candidates_commit_not_the_writes_later_one():
    assert ANSWERS["already there"].commit == TIP
    at = AtRelease(made=candidate(statement=STATEMENT))
    at.reply(put_reply(ANSWERS["already there"])).reply(head_reply(), name=HEAD)
    call = run_with(at).call
    assert call is not None
    assert migrate_call.asked(call.ask).commit == COMMIT
