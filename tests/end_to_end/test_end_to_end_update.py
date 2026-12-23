"""One Update, end to end, through the instance, the landlord, and Change Manager as each starts in
production, against fakes for everything outside SDS (`conftest`).

A newer version of an npm dependency, within its major version, is reported at Intake; Propose's
module writes the proposal version; the client, signed in at Change Manager, approves it there; Make
builds the candidate through the landlord's launch asks; Verify checks it; Release merges it through
a pull request, asks the landlord to deploy it, and reads the merged commit from the app; Watch and
report reads it again and deletes the round branch. With the app off the landlord's list, the deploy
is refused, and the work is stuck at Release on the refusal (D-143).
"""

import html
import json
import re

from sds.identity_and_secrets.landlord_deploy import Deploy
from sds.modules.github.reader import ENTRIES_KEY, LOCK_FILE
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import (
    Answer,
    Answered,
    Made,
    Outcome,
    Proposed,
    Replied,
    StageLine,
    Stuck,
)
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from tests.end_to_end.conftest import APP, APP_UUID, LATEST, LOCKED_ENTRY, until
from tests.fakes.hosting.conftest import HEALTH_PATH, VERSION_PATH
from tests.identity_and_secrets.conftest import LOGIN

ANSWER_FORM = re.compile(
    r'<form method="post" action="([^"]+/answer)"><input type="hidden" '
    r'name="fingerprint" value="([^"]+)">'
)


def approve_in_change_manager(running):
    """Signs in, opens the work's page from the list of works, and approves its proposal version
    in the form there."""
    browser = running.browser
    browser.sign_in()
    work = running.work()
    page = until(lambda: link_to(browser.request("GET", "/")[2], work), "the work's link")
    form = until(lambda: ANSWER_FORM.search(browser.request("GET", page)[2]), "the answer form")
    posted = {"fingerprint": html.unescape(form[2]), "choice": "approve", "reason": ""}
    status, _, _ = browser.post_form(html.unescape(form[1]), posted)
    assert status == 303


def link_to(home, work):
    return next(
        (
            html.unescape(path)
            for path, shown in re.findall(r'<a href="(/works/[^"]+)">([^<]+)</a>', home)
            if html.unescape(shown) == work
        ),
        None,
    )


def line_at(running, stage):
    return until(
        lambda: next((line for line in running.entries(StageLine) if line.stage is stage), None),
        f"a line at {stage.value}",
    )


def test_an_update_approved_in_change_manager_runs_through_all_seven_stages(start):
    running = start()
    approve_in_change_manager(running)
    line_at(running, Stage.WATCH_AND_REPORT)

    lines = running.entries(StageLine)
    assert [line.stage for line in lines] == list(Stage)
    assert all(line.outcome is Outcome.DONE for line in lines), [line.line for line in lines]
    [proposed] = running.entries(Proposed)
    [answered] = running.entries(Answered)
    assert answered.by == Actor(ActorKind.PERSON_AT_THE_CLIENT, LOGIN)
    assert (answered.answer, answered.fingerprint) == (
        Answer.APPROVE,
        fingerprint(proposed.version),
    )
    assert APPROVED_BY.read(lines[2].facts) is Approval.THE_CLIENT

    repository = running.repository
    merged = repository.branches[repository.default]
    [made] = running.entries(Made)
    assert repository.commits[merged]["parents"] == [made.candidate.base, made.candidate.commit]
    assert merged in lines[5].line
    assert merged in lines[6].line
    assert running.coolify.deployed == [(APP_UUID, merged)]
    assert running.app.commit == merged
    # House rule 4's lane reads first, and then the update's own stages.
    assert running.app.read == [
        (HEALTH_PATH, made.candidate.base),
        (HEALTH_PATH, made.candidate.base),
        (VERSION_PATH, merged),
        (VERSION_PATH, merged),
        (HEALTH_PATH, merged),
    ]
    lock = json.loads(repository.files_at(merged)[LOCK_FILE][1])
    assert lock[ENTRIES_KEY][LOCKED_ENTRY]["version"] == LATEST
    assert list(repository.branches) == [repository.default]
    assert running.router.unanswered == []


def test_a_refused_deploy_leaves_the_work_stuck_at_release_with_the_refusal(start):
    running = start(lists_the_app=False)
    approve_in_change_manager(running)
    [stuck] = until(lambda: running.entries(Stuck), "the work stuck")

    assert stuck.stage is Stage.RELEASE
    [deploy] = [
        replied.reply
        for replied in running.entries(Replied)
        if (replied.stage, replied.call_name) == (Stage.RELEASE, stuck.call_name)
    ]
    said = json.loads(deploy.data)
    assert (said["answer"], said["resource"]) == (Deploy.REFUSED.value, APP)
    assert [line.stage for line in running.entries(StageLine)] == list(Stage)[:5]
    assert running.coolify.deployed == []
    assert running.coolify.pinned == {}
    assert running.router.unanswered == []
