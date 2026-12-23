"""The GitHub station: each of the GitHub module's calls reaches its reader or writer once, with a
token asked for at that call, and replies as the module in the text its call reads back."""

import json
from dataclasses import replace

import pytest

from sds.checks.result import Answer
from sds.modules.github import (
    branch_delete_call,
    files_changed_call,
    head_call,
    locked_version_call,
    member_checks_call,
    put_call,
    revert_call,
    round_write_call,
    same_change_call,
    scripts_call,
)
from sds.modules.github.answers import Read
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_writer import revert_branch, round_branch
from sds.modules.github.files_changed_call import MODULE
from sds.modules.github.repository_token import RepositoryToken
from sds.modules.github.revert_answers import Revert
from sds.modules.github.round_write import RoundWrite
from sds.modules.github.same_change import Compared
from sds.modules.github.station import GitHubStation
from sds.modules.github.write_answers import Put
from sds.modules.health.call import MODULE as HEALTH
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModelCall, ModuleCall, PersonCall, reply_problem
from sds.orchestrator.stages import Stage
from sds.orchestrator.stations import Station, Stations
from tests.modules.github.branch_delete.conftest import Delete
from tests.modules.github.conftest import TIMEOUT, Made
from tests.modules.github.round_write.conftest import ASKED, github_ready
from tests.modules.github.station.conftest import (
    ACTOR,
    MEMBER,
    NO_TOKEN,
    NOW,
    RESOURCE,
    WORK_NAME,
    TheWorksRevert,
    asking,
    github_call,
    writing,
)
from tests.modules.github.writes.conftest import Write

BASE, COMMIT = "1" * 40, "2" * 40
REBUILT_BASE, REBUILT_COMMIT = "3" * 40, "4" * 40
NAME = "left-pad"
PATCH = "@@ -1 +1 @@\n-a = 1\n+a = 2"


def on_comparison(github, base, commit, *files):
    github.on(
        f"{Made.REPO}/compare/{base}...{commit}",
        Made.comparison("ahead", base, list(files), [{"sha": commit}]),
        page=1,
        per_page=1,
    )


def test_the_head_read_with_no_commit_gives_the_default_branchs_head(station, github):
    Write.on_default_branch(github)
    Write.on_tip(github, Write.VERIFIED)
    reply = station.call(github_call(head_call.ask_no_commit()))
    assert head_call.read_reply_no_commit(reply.data).value == Write.VERIFIED
    assert (reply.by, reply.acted_on, reply.deleted) == (ACTOR, (), ())


def test_the_head_read_about_a_commit_names_that_commit(station, github):
    Write.on_default_branch(github)
    Write.on_tip(github, Write.VERIFIED)
    reply = station.call(github_call(head_call.ask(COMMIT)))
    assert head_call.read_reply(reply.data, COMMIT).value == Write.VERIFIED


def test_the_files_read_gives_the_files_the_commit_changed(station, github):
    on_comparison(github, BASE, COMMIT, Made.file("docs/one.md"), Made.file("src/two.py"))
    reply = station.call(github_call(files_changed_call.ask(BASE, COMMIT)))
    read = files_changed_call.read_reply(reply.data, BASE, COMMIT)
    assert read.value == frozenset({"docs/one.md", "src/two.py"})


def test_the_member_checks_read_gives_how_the_required_checks_stand(station, github):
    Write.on_default_branch(github)
    github.on(
        f"{Made.REPO}/branches/{Write.BRANCH}/protection/required_status_checks",
        Made.protection("tests"),
    )
    Made.on_check_runs(github, COMMIT, Made.check_runs(Made.run(head=COMMIT)))
    reply = station.call(github_call(member_checks_call.ask(COMMIT)))
    checks = member_checks_call.read_reply(reply.data, COMMIT)
    assert (checks.answer, checks.required) == (Answer.PASSED, ("tests",))
    assert (reply.by, reply.acted_on, reply.deleted) == (ACTOR, (), ())


def test_the_scripts_read_says_whether_the_scripts_differ(station, github):
    for commit, script in ((BASE, "vitest run"), (COMMIT, "true")):
        text = json.dumps({"scripts": {"test": script}})
        Made.on_manifest(github, commit, Made.manifest_contents(text))
    reply = station.call(github_call(scripts_call.ask(BASE, COMMIT)))
    read = scripts_call.read_reply(reply.data, BASE, COMMIT)
    assert (read.answer, read.value) == (Read.THE_ANSWER, True)
    assert reply.acted_on == ()


def test_the_locked_version_read_gives_each_sides_version(station, github):
    def locking(version):
        entry = {f"node_modules/{NAME}": {"version": version}}
        return Made.contents(Made.lock(entry))

    Made.on_lock(github, BASE, locking("1.0.0"))
    Made.on_lock(github, COMMIT, locking("1.1.0"))
    reply = station.call(github_call(locked_version_call.ask(NAME, BASE, COMMIT)))
    at_base, at_commit = locked_version_call.read_reply(reply.data, NAME, BASE, COMMIT)
    assert (at_base.value, at_commit.value) == ("1.0.0", "1.1.0")


def test_the_same_change_comparison_compares_both_rounds_lines_and_modes(station, github):
    rounds = same_change_call.Rounds(BASE, COMMIT, REBUILT_BASE, REBUILT_COMMIT)
    for base, commit in ((BASE, COMMIT), (REBUILT_BASE, REBUILT_COMMIT)):
        on_comparison(github, base, commit, Made.file("app/menu.py", patch=PATCH))
        Made.on_modes(github, commit, "e" * 40, Made.entry("app/menu.py"))
    reply = station.call(github_call(same_change_call.ask(rounds)))
    assert same_change_call.read_reply(reply.data, rounds).answer is Compared.THE_SAME


def test_the_same_change_comparison_reads_no_mode_when_a_rounds_lines_cant_be_read(station, github):
    rounds = same_change_call.Rounds(BASE, COMMIT, REBUILT_BASE, REBUILT_COMMIT)
    on_comparison(github, BASE, COMMIT, Made.file("app/menu.py", patch=PATCH))
    reply = station.call(github_call(same_change_call.ask(rounds)))
    assert same_change_call.read_reply(reply.data, rounds).answer is Compared.COULDNT_CHECK
    assert not any("/commits/" in sent.path for sent in github.sent)


def test_the_put_is_done_and_acts_on_the_member(station, github):
    Write.ready(github, Write.CANDIDATE)
    Write.on_write(github, Write.ref(Write.CANDIDATE))
    asked = writing(put_call.ask(Write.CANDIDATE, Write.VERIFIED))
    reply = station.call(asked)
    answer = put_call.read_reply(reply.data, Write.CANDIDATE, Write.VERIFIED)
    assert (answer.answer, answer.commit) == (Put.DONE, Write.CANDIDATE)
    assert (reply.acted_on, reply.deleted) == ((MEMBER,), ())
    assert reply_problem(asked, reply) is None


def test_a_put_for_a_branch_that_requires_a_pull_request_opens_it_from_the_rounds_branch(
    station, github
):
    """The station names the round's branch from the work's name outside the record and the call's
    round."""
    Write.on_default_branch(github, protected=True)
    protection = {
        "required_status_checks": {"strict": True, "contexts": []},
        "required_pull_request_reviews": {},
    }
    github.on(f"{Write.REPO}/branches/{Write.BRANCH}/protection", protection)
    Write.on_tip(github, Write.VERIFIED)
    Write.on_ancestry(github, Write.CANDIDATE, Write.VERIFIED, is_ancestor=False)
    Write.on_ancestry(github, Write.VERIFIED, Write.CANDIDATE, is_ancestor=True)
    station.call(writing(put_call.ask(Write.CANDIDATE, Write.VERIFIED)))
    [listed] = [sent for sent in github.sent if sent.path == f"{Write.REPO}/pulls"]
    assert listed.query["head"] == f"example-owner:{round_branch(WORK_NAME, 1)}"


def test_a_put_asked_without_the_works_name_outside_is_refused_before_anything_is_sent(
    station, github
):
    put = replace(writing(put_call.ask(Write.CANDIDATE, Write.VERIFIED)), work_name=None)
    with pytest.raises(ValueError, match="the work's name outside"):
        station.call(put)
    assert github.sent == []


def test_the_rollback_is_done_and_acts_on_the_member(station, github):
    TheWorksRevert.ready(github)
    rollback = TheWorksRevert.ROLLBACK
    asked = writing(revert_call.ask(rollback))
    reply = station.call(asked)
    answer = revert_call.read_reply(reply.data, rollback)
    assert (answer.answer, answer.commit) == (Revert.DONE, TheWorksRevert.REVERT)
    assert reply.acted_on == (MEMBER,)
    assert reply_problem(asked, reply) is None


def test_a_put_at_watch_and_report_opens_its_pull_request_from_the_rollbacks_branch(
    station, github
):
    Write.on_default_branch(github, protected=True)
    protection = {
        "required_status_checks": {"strict": True, "contexts": []},
        "required_pull_request_reviews": {},
    }
    github.on(f"{Write.REPO}/branches/{Write.BRANCH}/protection", protection)
    Write.on_tip(github, Write.VERIFIED)
    Write.on_ancestry(github, Write.CANDIDATE, Write.VERIFIED, is_ancestor=False)
    Write.on_ancestry(github, Write.VERIFIED, Write.CANDIDATE, is_ancestor=True)
    put = writing(put_call.ask(Write.CANDIDATE, Write.VERIFIED))
    station.call(replace(put, stage=Stage.WATCH_AND_REPORT))
    [listed] = [sent for sent in github.sent if sent.path == f"{Write.REPO}/pulls"]
    assert listed.query["head"] == f"example-owner:{TheWorksRevert.BRANCH}"


@pytest.mark.parametrize(
    "branch",
    [revert_branch(WORK_NAME, 2), round_branch(WORK_NAME, 1), f"sds/{'c' * 20}/revert-1"],
    ids=["another round's", "the round's own", "another work's"],
)
def test_a_rollback_on_a_branch_that_isnt_its_works_is_refused_sending_nothing(
    station, github, branch
):
    rollback = replace(TheWorksRevert.ROLLBACK, branch=branch)
    with pytest.raises(ValueError):
        station.call(writing(revert_call.ask(rollback)))
    assert github.sent == []


def test_a_rollback_asked_without_the_works_name_outside_is_refused_sending_nothing(
    station, github
):
    asked = replace(writing(revert_call.ask(TheWorksRevert.ROLLBACK)), work_name=None)
    with pytest.raises(ValueError, match="the work's name outside"):
        station.call(asked)
    assert github.sent == []


def test_the_branch_delete_deletes_the_branch_it_names(station, github):
    Delete.ready(github)
    branch = Delete.BRANCH
    asked = github_call(
        branch_delete_call.ask(branch, Delete.COMMIT), may_act_on=(branch,), may_delete=(branch,)
    )
    reply = station.call(asked)
    answer = branch_delete_call.read_reply(reply.data, branch, Delete.COMMIT)
    assert answer.answer is BranchDelete.DELETED
    assert (reply.acted_on, reply.deleted) == ((branch,), (branch,))
    assert reply_problem(asked, reply) is None


def test_the_rounds_write_reads_the_launch_out_and_writes_it(station, github, read_out):
    github_ready(github)
    asked = writing(round_write_call.ask(ASKED))
    reply = station.call(asked)
    answer = round_write_call.read_reply(reply.data, ASKED)
    assert answer.answer is RoundWrite.WRITTEN
    assert read_out.asked == [ASKED.launch]
    assert reply.acted_on == (MEMBER,)
    assert reply_problem(asked, reply) is None


def test_a_write_that_doesnt_act_acts_on_nothing(station, github):
    Write.ready(github, Write.ELSEWHERE)
    Write.on_ancestry(github, Write.CANDIDATE, Write.ELSEWHERE, is_ancestor=False)
    reply = station.call(writing(put_call.ask(Write.CANDIDATE, Write.VERIFIED)))
    answer = put_call.read_reply(reply.data, Write.CANDIDATE, Write.VERIFIED)
    assert answer.answer is Put.REFUSED
    assert reply.acted_on == ()


def test_the_token_is_asked_for_the_repository_at_each_call(station, github, tokens):
    Write.on_default_branch(github)
    Write.on_tip(github, Write.VERIFIED)
    station.call(github_call(head_call.ask_no_commit()))
    station.call(github_call(head_call.ask_no_commit()))
    assert tokens.asked == [(RESOURCE, "example-owner/example-app", NOW)] * 2


@pytest.mark.parametrize(
    ("asked", "read"),
    [
        (
            github_call(head_call.ask_no_commit()),
            lambda data: head_call.read_reply_no_commit(data).answer is Read.COULDNT_CHECK,
        ),
        (
            github_call(member_checks_call.ask(COMMIT)),
            lambda data: member_checks_call.read_reply(data, COMMIT).answer is Answer.COULDNT_CHECK,
        ),
        (
            github_call(scripts_call.ask(BASE, COMMIT)),
            lambda data: scripts_call.read_reply(data, BASE, COMMIT).answer is Read.COULDNT_CHECK,
        ),
        (
            writing(put_call.ask(Write.CANDIDATE, Write.VERIFIED)),
            lambda data: (
                put_call.read_reply(data, Write.CANDIDATE, Write.VERIFIED).answer
                is Put.COULDNT_CHECK
            ),
        ),
        (
            writing(round_write_call.ask(ASKED)),
            lambda data: (
                round_write_call.read_reply(data, ASKED).answer is RoundWrite.COULDNT_CHECK
            ),
        ),
    ],
    ids=["a read", "the member's checks read", "the scripts read", "a write", "a round's write"],
)
def test_with_no_token_the_call_is_couldnt_check_and_nothing_is_sent(
    station, github, tokens, read_out, asked, read
):
    tokens.answer = NO_TOKEN
    reply = station.call(asked)
    assert read(reply.data)
    assert (github.sent, read_out.asked, reply.acted_on) == ([], [], ())


@pytest.mark.parametrize(
    "call",
    [
        ModuleCall(name="c", ask=head_call.ask_no_commit(), module=HEALTH),
        PersonCall(name="c", ask=head_call.ask_no_commit(), of=ActorKind.WARDEN),
        ModelCall(name="c", ask=head_call.ask_no_commit()),
    ],
    ids=["another module", "a person", "a model"],
)
def test_a_call_not_to_the_github_module_is_refused_sending_nothing(station, github, call):
    with pytest.raises(ValueError):
        station.call(asking(call))
    assert github.sent == []


def test_the_station_is_a_station_the_conveyor_takes(outbound, the_repository, read_out, github):
    station: Station = GitHubStation(ACTOR, outbound, the_repository, read_out, timeout=TIMEOUT)
    stations = Stations(person=station, model=None, modules={MODULE: station})
    asked = github_call(head_call.ask_no_commit())
    assert stations.taking(asked.call, stations.stands_in_for(asked.call)) is station
    Write.on_default_branch(github)
    Write.on_tip(github, Write.VERIFIED)
    reply = station.call(asked)
    assert reply is not None
    assert reply_problem(asked, reply) is None


@pytest.mark.parametrize(
    "actor", [Actor(ActorKind.INSTANCE, "the instance"), Actor(ActorKind.MODEL, "a model"), None]
)
def test_a_station_replies_only_as_a_module(outbound, the_repository, read_out, actor):
    with pytest.raises(ValueError):
        GitHubStation(actor, outbound, the_repository, read_out, timeout=TIMEOUT)


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), True, "5"])
def test_a_timeout_of_another_shape_is_refused_at_construction(
    outbound, the_repository, read_out, timeout
):
    with pytest.raises(ValueError):
        GitHubStation(ACTOR, outbound, the_repository, read_out, timeout=timeout)


@pytest.mark.parametrize(
    "given",
    [{"repository": "example-owner/example-app"}, {"read_out": "read out"}],
    ids=["a repository", "a read-out"],
)
def test_a_repository_or_read_out_of_another_shape_is_refused_at_construction(
    outbound, the_repository, read_out, given
):
    built = {"repository": the_repository, "read_out": read_out} | given
    with pytest.raises(ValueError):
        GitHubStation(ACTOR, outbound, built["repository"], built["read_out"], timeout=TIMEOUT)


@pytest.mark.parametrize(
    "given",
    [
        {"member": " "},
        {"repository": "example-owner/example-app"},
        {"resource": "Not A Name"},
        {"tokens": object()},
        {"clock": NOW},
    ],
    ids=["a member", "a repository", "a landlord name", "a token source", "a clock"],
)
def test_a_repository_token_of_another_shape_is_refused(repository, tokens, given):
    built = {
        "member": MEMBER,
        "repository": repository,
        "resource": RESOURCE,
        "tokens": tokens,
        "clock": lambda: NOW,
    }
    with pytest.raises(ValueError):
        RepositoryToken(**(built | given))


def test_each_call_the_station_takes_has_its_own_asks_keys():
    keys = [
        frozenset(),
        head_call.ASK_KEYS,
        files_changed_call.ASK_KEYS,
        locked_version_call.ASK_KEYS,
        same_change_call.ASK_KEYS,
        member_checks_call.ASK_KEYS,
        scripts_call.ASK_KEYS,
        put_call.ASK_KEYS,
        revert_call.ASK_KEYS,
        branch_delete_call.ASK_KEYS,
        round_write_call.ASK_KEYS,
    ]
    assert len(set(keys)) == len(keys)
