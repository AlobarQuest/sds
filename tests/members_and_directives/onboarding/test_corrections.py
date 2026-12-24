"""Onboarding run again for a member that's onboarded: what changed is proposed to the client, and
once they approve it, it's what every reader of the member's parts gives. Until then, and after they
refuse it, the last approved onboarding stays in force."""

from dataclasses import replace

import pytest

from sds.checks.result import Answer as CheckAnswer
from sds.identity_and_secrets.landlord_create_reply import couldnt_create
from sds.members_and_directives.feature_in_force import FeatureIs
from sds.members_and_directives.footprint import Databases, Deploys
from sds.members_and_directives.on_the_record import MembersOnTheRecord
from sds.members_and_directives.onboard import PROPOSED_BEFORE, Step
from sds.members_and_directives.onboarding_file import onboarding_from
from sds.members_and_directives.people import Client, Portfolio
from sds.members_and_directives.readiness import ADDRESSES_ITEM, ReadyFor
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.health.answers import HealthAnswer
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.orchestrator.entries import Answer
from sds.record.member_parts import HowOnboarded
from sds.record.onboarding_approval import latest_proposed
from sds.record.onboarding_in_force import in_force
from tests.members_and_directives.on_the_record.conftest import never_deployed
from tests.members_and_directives.onboarding.conftest import (
    ANOTHER_DATABASE,
    CHANGE_MANAGER,
    CLIENT,
    DATABASE,
    FOOTPRINT,
    MEMBER,
    MOVED,
    NO_CREATES,
    NOW,
    WARDEN,
    WITH_ANOTHER_DATABASE,
    answer,
    deployed,
)
from tests.members_and_directives.readiness.conftest import FakeApp, couldnt


@pytest.fixture
def reads(record):
    client = Client(CLIENT, "the instance's settings")
    return MembersOnTheRecord(record, record, client, never_deployed)


def names(reads):
    _, databases = reads.databases(MEMBER)
    assert type(databases) is Databases
    return databases.names


def health_host(reads):
    _, part = reads.release_part(MEMBER)
    assert type(part) is Deploys
    return part.health_host


def asked(landlord):
    return [(kind, ask.resource) for kind, ask in landlord.asked]


def features(record):
    force = in_force(record.entries(MEMBER))
    assert force is not None
    return force.onboarded.features


def test_a_database_added_later_is_proposed_approved_and_then_on_the_footprint_backups_read(
    run, onboarded, record, landlord, reads
):
    assert run(WITH_ANOTHER_DATABASE).step is Step.PROPOSED
    assert run(WITH_ANOTHER_DATABASE).step is Step.AWAITING
    assert names(reads) == (DATABASE,)
    answer(record)
    assert run(WITH_ANOTHER_DATABASE).step is Step.ONBOARDED
    assert names(reads) == (DATABASE, ANOTHER_DATABASE)
    assert ReadyFor.BACKUPS in features(record)
    assert asked(landlord) == [("database", ANOTHER_DATABASE)]


def test_a_new_health_address_is_proposed_approved_and_then_on_the_release_part(
    run, onboarded, record, landlord, reads
):
    assert run(MOVED).step is Step.PROPOSED
    assert health_host(reads) == "app.example.test"
    answer(record)
    assert run(MOVED).step is Step.ONBOARDED
    assert health_host(reads) == "new.example.test"
    assert landlord.asked == []


def test_a_change_refused_leaves_the_last_approved_onboarding_in_force(
    run, onboarded, record, landlord, reads
):
    run(WITH_ANOTHER_DATABASE)
    answer(record, Answer.REFUSE)
    assert run(WITH_ANOTHER_DATABASE).step is Step.REFUSED_BY_THE_CLIENT
    assert names(reads) == (DATABASE,)
    assert landlord.asked == []


def test_a_proposal_alone_never_takes_a_member_out_of_service(run, onboarded, record, reads):
    run(MOVED)
    members = reads.members()
    assert type(members) is Portfolio
    assert [member.name for member in members.members] == [MEMBER.name]
    assert reads.npm_members() == (MEMBER,)


def test_changed_readiness_alone_is_proposed_and_its_features_are_on_once_approved(
    run, onboarded, record, repository
):
    assert ReadyFor.UPDATE in features(record)
    repository.manifest = GitHubAnswer("the manifest", Read.NOT_THERE)
    assert run().step is Step.PROPOSED
    assert ReadyFor.UPDATE in features(record)
    answer(record)
    assert run().step is Step.ONBOARDED
    assert ReadyFor.UPDATE not in features(record)


ALL_BUT_MIGRATIONS = (ReadyFor.UPDATE, ReadyFor.DEPLOY, ReadyFor.BACKUPS)


def test_the_app_onboarding_creates_has_deploy_on_before_and_after_its_first_deploy(
    run, onboarded, record, reads, app, deploys
):
    assert features(record) == ALL_BUT_MIGRATIONS
    assert reads.feature(MEMBER, ReadyFor.DEPLOY).answer is FeatureIs.ON
    assert run().step is Step.ALREADY_ONBOARDED
    deployed(app, deploys)
    assert run().step is Step.ALREADY_ONBOARDED
    assert features(record) == ALL_BUT_MIGRATIONS


def test_an_onboarding_approved_with_deploy_off_keeps_it_off_until_a_correction_turns_it_on(
    run, record, reads
):
    """One approved before a created app's addresses were named says Deploy couldn't be checked, and
    not why: the client approved it off."""
    run()
    proposed = latest_proposed(record.entries(MEMBER))
    assert proposed is not None
    named = tuple(each for each in proposed.missing if each[1].what != ADDRESSES_ITEM)
    record.kept[-1] = replace(proposed, missing=named)
    answer(record)
    run()
    assert reads.feature(MEMBER, ReadyFor.DEPLOY).answer is FeatureIs.OFF
    assert run().step is Step.PROPOSED
    answer(record)
    assert run().step is Step.ONBOARDED
    assert reads.feature(MEMBER, ReadyFor.DEPLOY).answer is FeatureIs.ON


def test_an_unchanged_run_proposes_nothing_asks_nothing_and_says_so(
    run, onboarded, record, landlord
):
    kept = record.entries(MEMBER)
    outcome = run()
    assert outcome.step is Step.ALREADY_ONBOARDED
    assert "nothing changed" in outcome.step.value
    assert (record.entries(MEMBER), landlord.asked) == (kept, [])


def test_an_unchanged_run_after_a_correction_proposes_nothing(run, onboarded, record):
    run(WITH_ANOTHER_DATABASE)
    answer(record)
    run(WITH_ANOTHER_DATABASE)
    kept = record.entries(MEMBER)
    assert run(WITH_ANOTHER_DATABASE).step is Step.ALREADY_ONBOARDED
    assert record.entries(MEMBER) == kept


def test_a_feature_thats_on_and_cant_be_checked_now_is_couldnt_check_and_proposes_nothing(
    run, onboarded, record, repository
):
    repository.head = couldnt("the head", status=502)
    kept = record.entries(MEMBER)
    outcome = run()
    assert outcome.step is Step.COULDNT_CHECK
    assert "Update" in outcome.reason
    assert record.entries(MEMBER) == kept


def test_a_changed_footprint_isnt_proposed_while_a_feature_thats_on_cant_be_checked(
    run, onboarded, record, repository
):
    """Approving it would turn the feature off for a fault that may pass."""
    kept = record.entries(MEMBER)
    head = repository.head
    repository.head = couldnt("the head", status=502)
    outcome = run(WITH_ANOTHER_DATABASE)
    assert (outcome.step, "Update" in outcome.reason) == (Step.COULDNT_CHECK, True)
    assert record.entries(MEMBER) == kept
    repository.head = head
    assert run(WITH_ANOTHER_DATABASE).step is Step.PROPOSED


def test_something_lacked_that_cant_be_read_now_isnt_taken_as_there(
    run, onboarded, record, repository, app, deploys
):
    repository.files["Dockerfile"] = GitHubAnswer("Dockerfile", Read.NOT_THERE)
    deployed(app, deploys)
    app.health = HealthAnswer(CheckAnswer.FAILED, reason="the app answered 500, not 200")
    assert run().step is Step.PROPOSED
    answer(record)
    assert run().step is Step.ONBOARDED
    app.health = HealthAnswer(CheckAnswer.COULDNT_CHECK, reason="no answer")
    outcome = run()
    assert (outcome.step, "Deploy" in outcome.reason) == (Step.COULDNT_CHECK, True)
    app.health = HealthAnswer(CheckAnswer.PASSED)
    assert run().step is Step.PROPOSED


def test_an_app_that_answered_before_and_is_down_now_isnt_taken_as_not_deployed_yet(
    run, onboarded, record, app, deploys
):
    running = FakeApp().running_commit
    deployed(app, deploys)
    app.health = HealthAnswer(CheckAnswer.FAILED, reason="the app answered 500, not 200")
    run()
    answer(record)
    assert run().step is Step.ONBOARDED
    assert ReadyFor.DEPLOY not in features(record)
    app.running_commit = RunningCommitAnswer(Report.COULDNT_CHECK, reason="no answer")
    outcome = run()
    assert (outcome.step, "Deploy" in outcome.reason) == (Step.COULDNT_CHECK, True)
    assert run(WITH_ANOTHER_DATABASE).step is Step.COULDNT_CHECK
    app.running_commit, app.health = running, HealthAnswer(CheckAnswer.PASSED)
    assert run().step is Step.PROPOSED


def test_a_created_app_thats_deployed_and_now_down_is_couldnt_check_and_proposes_nothing(
    run, onboarded, record, app, deploys
):
    down = (app.running_commit, app.health, app.https)
    deployed(app, deploys)
    assert run().step is Step.ALREADY_ONBOARDED
    app.running_commit, app.health, app.https = down
    kept = record.entries(MEMBER)
    for text in (FOOTPRINT, WITH_ANOTHER_DATABASE):
        outcome = run(text)
        assert (outcome.step, "Deploy" in outcome.reason) == (Step.COULDNT_CHECK, True)
    assert record.entries(MEMBER) == kept
    deployed(app, deploys)
    assert run().step is Step.ALREADY_ONBOARDED


def test_a_down_app_is_never_proposed_with_deploy_off_whatever_answers_for_it(
    run, onboarded, record, app, deploys
):
    """A server in front of the app may answer its health check while the app is down."""
    deployed(app, deploys)
    app.running_commit = RunningCommitAnswer(Report.COULDNT_CHECK, reason="answered 503")
    app.health = HealthAnswer(CheckAnswer.FAILED, reason="the app answered 503, not 200")
    assert run().step is Step.COULDNT_CHECK
    assert ReadyFor.DEPLOY in features(record)


def test_an_app_whose_deploys_cant_be_read_is_couldnt_check(run, onboarded, record, deploys):
    kept = record.entries(MEMBER)
    deploys.error = OSError("made-up-row-text")
    outcome = run()
    assert (outcome.step, outcome.reason) == (
        Step.COULDNT_CHECK,
        "onboarding stopped: OSError",
    )
    assert record.entries(MEMBER) == kept


def test_readiness_refused_isnt_proposed_again_until_it_changes(run, onboarded, record, repository):
    repository.manifest = GitHubAnswer("the manifest", Read.NOT_THERE)
    run()
    answer(record, Answer.REFUSE)
    assert run().step is Step.REFUSED_BY_THE_CLIENT
    repository.files["Dockerfile"] = GitHubAnswer("Dockerfile", Read.NOT_THERE)
    assert run().step is Step.PROPOSED


def test_the_first_file_run_again_while_a_change_waits_proposes_nothing(run, onboarded, record):
    run(MOVED)
    kept = record.entries(MEMBER)
    assert run().step is Step.ALREADY_ONBOARDED
    assert record.entries(MEMBER) == kept


def test_what_left_the_footprint_is_named_and_nothing_is_removed(run, onboarded, record, landlord):
    run(WITH_ANOTHER_DATABASE)
    answer(record)
    run(WITH_ANOTHER_DATABASE)
    landlord.asked.clear()
    gone = WITH_ANOTHER_DATABASE.replace(f'"{DATABASE}", ', "").replace(
        f"{DATABASE} = {{ cpu_millicores = 250, memory_mib = 256 }}, ", ""
    )
    assert run(gone).left == (f"the database {DATABASE}",)
    answer(record)
    outcome = run(gone)
    assert (outcome.step, outcome.left) == (Step.ONBOARDED, (f"the database {DATABASE}",))
    assert landlord.asked == []


def test_a_database_that_left_and_comes_back_isnt_created_a_second_time(
    run, onboarded, record, landlord, reads
):
    for text in (WITH_ANOTHER_DATABASE, NO_CREATES, WITH_ANOTHER_DATABASE):
        run(text)
        answer(record)
        assert run(text).step is Step.ONBOARDED
    assert names(reads) == (DATABASE, ANOTHER_DATABASE)
    assert asked(landlord) == [("database", ANOTHER_DATABASE)]


def test_a_create_thats_not_done_leaves_the_last_approved_onboarding_in_force(
    run, onboarded, record, landlord, reads
):
    run(WITH_ANOTHER_DATABASE)
    answer(record)
    landlord.answers[ANOTHER_DATABASE] = couldnt_create("no answer: TimeoutError")
    outcome = run(WITH_ANOTHER_DATABASE)
    assert outcome.step is Step.COULDNT_CHECK
    assert ANOTHER_DATABASE in outcome.reason
    assert names(reads) == (DATABASE,)


def test_an_onboarding_waiting_before_another_isnt_proposed_last_again(run, onboarded, record):
    """Nothing came in force between the two, so it's the same onboarding."""
    run(MOVED)
    moved_again = MOVED.replace("new.example.test", "newer.example.test")
    run(moved_again)
    outcome = run(MOVED)
    assert (outcome.step, outcome.reason) == (Step.REFUSED, PROPOSED_BEFORE)
    proposed = latest_proposed(record.entries(MEMBER))
    assert proposed is not None and proposed.deploys is not None
    assert proposed.deploys.health_host == "newer.example.test"


def test_an_onboarding_in_force_before_is_proposed_again_over_the_one_in_force_now(
    run, onboarded, record, reads
):
    moved_again = MOVED.replace("new.example.test", "newer.example.test")
    for text in (MOVED, moved_again, MOVED):
        assert run(text).step is Step.PROPOSED
        answer(record)
        assert run(text).step is Step.ONBOARDED
    assert health_host(reads) == "new.example.test"


def test_a_member_onboarded_by_hand_is_proposed_to_the_client(run, record, landlord, reads):
    """Its entry is from before there were proposals, so Change Manager may not be there yet."""
    file = onboarding_from(NO_CREATES, CLIENT, WARDEN, NOW)
    record.kept.append(replace(file, how=HowOnboarded.BY_HAND))
    assert run(NO_CREATES).step is Step.PROPOSED
    assert asked(landlord) == [("change manager", CHANGE_MANAGER)]
    answer(record)
    assert run(NO_CREATES).step is Step.ONBOARDED
    assert names(reads) == (DATABASE,)
    assert ReadyFor.UPDATE in features(record)
