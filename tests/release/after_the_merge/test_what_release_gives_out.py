"""What Release's stage gives out once this round's write landed: the footprint Release part passed
in says. An app that doesn't deploy gives a done line naming the candidate's commit; an app that
deploys asks for the head first; no part passed in raises by name. Before the write has a reply,
only an app that deploys is read first, for its health; the part changes no other earlier case."""

import pytest

from sds.modules.github import head_call
from sds.modules.github.files_changed_call import MODULE
from sds.modules.github.write_answers import Why
from sds.modules.health import call as health
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import try_name
from sds.release.deploy import HEAD
from sds.release.stage import (
    DOESNT_DEPLOY,
    PUT,
    NoReleasePartError,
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
def test_an_app_that_deploys_asks_for_the_head_about_the_candidates_commit(name):
    returned = run_with(landed(name), deploys())
    assert returned.outcome is Outcome.CALL
    assert returned.call is not None
    assert returned.call.name == HEAD
    assert head_call.asked(returned.call.ask) == COMMIT


@pytest.mark.parametrize("name", LANDED)
def test_no_part_passed_in_raises_by_name(name):
    at = landed(name)
    at.part = None
    raised = at.raised(NoReleasePartError)
    assert str(raised).startswith(f"{WORK}: ")


def _a_persons_reply():
    reply = put_reply(ANSWERS["done"], by=CLIENT)
    return AtRelease().reply(reply, stood_in_for=MODULE)


def _asked_again():
    return AtRelease().reply(put_reply(ANSWERS["couldn't check"]))


EARLIER = {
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


@pytest.mark.parametrize(
    ("part", "module"),
    [(doesnt_deploy(), MODULE), (deploys(), health.MODULE)],
    ids=["doesnt deploy", "deploys"],
)
def test_with_no_reply_yet_only_an_app_that_deploys_is_read_before_the_write(part, module):
    returned = run_with(AtRelease(), part)
    assert isinstance(returned.call, ModuleCall)
    assert returned.call.module == module


@pytest.mark.parametrize("part", [doesnt_deploy(), deploys()], ids=["doesnt deploy", "deploys"])
def test_the_part_changes_no_persons_reply(part):
    at = _a_persons_reply()
    with pytest.raises(NotByTheModuleError):
        run_with(at, part)


def test_the_asked_again_call_is_the_next_try_with_or_without_a_part():
    returned = run_with(_asked_again(), doesnt_deploy())
    assert returned.call is not None
    assert returned.call.name == try_name(PUT, 2)
