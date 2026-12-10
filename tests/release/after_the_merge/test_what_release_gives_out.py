"""What Release's stage gives out once this round's write landed: the footprint Release part passed
in says. An app that doesn't deploy gives a done line naming the candidate's commit; an app that
deploys isn't built; no part passed in raises by name. The part changes no earlier case."""

import pytest

from sds.modules.github.files_changed_call import MODULE
from sds.modules.github.write_answers import Why
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import try_name
from sds.release.stage import (
    DOESNT_DEPLOY,
    PUT,
    THE_DEPLOY,
    NoReleasePartError,
    NotBuiltError,
    NotByTheModuleError,
    ReleaseStage,
)
from tests.release.after_the_merge.conftest import deploys, doesnt_deploy, landed, run_with
from tests.release.conftest import ANSWERS, CLIENT, COMMIT, TIP, WORK, AtRelease, put_reply

LANDED = ["done", "already there"]


@pytest.mark.parametrize("name", LANDED)
def test_an_app_that_doesnt_deploy_gives_a_done_line_naming_the_candidates_commit(name):
    returned = run_with(landed(name), doesnt_deploy())
    assert returned.outcome is Outcome.DONE
    assert returned.line == f"the candidate's commit {COMMIT} {DOESNT_DEPLOY}"
    assert (returned.call, returned.names, returned.facts, returned.stuck_on) == (
        None,
        (),
        (),
        None,
    )


def test_the_done_line_never_names_the_later_commit_the_reply_names():
    returned = run_with(landed("already there"), doesnt_deploy())
    assert ANSWERS["already there"].commit == TIP
    assert TIP not in returned.line


@pytest.mark.parametrize("name", LANDED)
def test_an_app_that_deploys_isnt_built(name):
    with pytest.raises(NotBuiltError) as raised:
        run_with(landed(name), deploys())
    assert str(raised.value) == f"{WORK}: Release stops at the write's reply: {THE_DEPLOY}"


@pytest.mark.parametrize("name", LANDED)
def test_no_part_passed_in_raises_by_name(name):
    raised = landed(name).raised(NoReleasePartError)
    assert str(raised).startswith(f"{WORK}: ")


def _a_persons_reply():
    reply = put_reply(ANSWERS["done"], by=CLIENT)
    return AtRelease().reply(reply, stood_in_for=MODULE)


def _asked_again():
    return AtRelease().reply(put_reply(ANSWERS["couldn't check"]))


EARLIER = {
    "no reply yet": AtRelease,
    "couldn't check, asked again": _asked_again,
    "the default branch moved": lambda: AtRelease().reply(
        put_reply(ANSWERS[f"refused: {Why.BRANCH_MOVED.name}"])
    ),
    "stuck": lambda: AtRelease().reply(put_reply(ANSWERS[f"refused: {Why.GITHUB.name}"])),
}


@pytest.mark.parametrize("part", [doesnt_deploy(), deploys()], ids=["doesnt deploy", "deploys"])
@pytest.mark.parametrize("case", EARLIER.values(), ids=EARLIER.keys())
def test_the_part_changes_no_earlier_case(case, part):
    at = case()
    assert run_with(at, part) == ReleaseStage().run(at.given())


@pytest.mark.parametrize("part", [doesnt_deploy(), deploys()], ids=["doesnt deploy", "deploys"])
def test_the_part_changes_no_persons_reply(part):
    at = _a_persons_reply()
    with pytest.raises(NotByTheModuleError):
        run_with(at, part)


def test_the_asked_again_call_is_the_next_try_with_or_without_a_part():
    returned = run_with(_asked_again(), doesnt_deploy())
    assert returned.call is not None
    assert returned.call.name == try_name(PUT, 2)
