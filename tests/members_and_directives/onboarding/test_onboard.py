"""The onboarding command's steps: each run reads the member's record and does the next step,
Change Manager and the proposal first, then, once the client approves, the creates and onboarding's
entry. A run that can't go on stops with its reason, and records nothing as onboarded."""

import pytest

from sds.checks.result import Answer as CheckAnswer
from sds.identity_and_secrets.landlord_create_reply import Create, CreateAnswer, couldnt_create
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.members_and_directives.onboard import Outcome, Step
from sds.members_and_directives.readiness import TAKING_IT_OVER, AddedBy, ReadyFor
from sds.members_and_directives.update_readiness import SECRETS_ITEM
from sds.modules.github.answers import GitHubAnswer, Read
from sds.orchestrator.entries import Answer
from sds.record.member_parts import HowOnboarded, Onboarded
from sds.record.onboarding_entries import OnboardingProposed
from tests.members_and_directives.onboarding.conftest import (
    ANOTHER_DATABASE,
    APP,
    CHANGE_MANAGER,
    CREATES,
    DATABASE,
    FOOTPRINT,
    HOLDS_SECRETS,
    MEMBER,
    NOW,
    WARDEN,
    WITH_ANOTHER_DATABASE,
    answer,
)
from tests.record.conftest import InMemoryMemberRecord

APP_AND_DATABASE = [("database", DATABASE), ("app", APP)]


def kinds(record):
    return [type(entry) for entry in record.entries(MEMBER)]


def asked(landlord):
    return [(kind, ask.resource) for kind, ask in landlord.asked]


def proposed_on(record):
    [proposed] = [each for each in record.entries(MEMBER) if type(each) is OnboardingProposed]
    return proposed


def test_the_first_run_asks_for_change_manager_proposes_and_onboards_nothing(run, record, landlord):
    outcome = run()
    assert outcome.step is Step.PROPOSED
    assert asked(landlord) == [("change manager", CHANGE_MANAGER)]
    assert kinds(record) == [OnboardingProposed]
    proposed = proposed_on(record)
    assert proposed.by == WARDEN
    assert dict(proposed.readiness)[ReadyFor.UPDATE] is CheckAnswer.PASSED


def test_a_second_run_before_the_clients_answer_changes_and_asks_nothing(run, record, landlord):
    run()
    kept = record.entries(MEMBER)
    outcome = run()
    assert outcome.step is Step.AWAITING
    assert record.entries(MEMBER) == kept
    assert len(landlord.asked) == 1


def test_once_approved_it_asks_the_creates_then_writes_onboardings_entry(run, record, landlord):
    run()
    answer(record)
    landlord.asked.clear()
    outcome = run()
    assert outcome.step is Step.ONBOARDED
    assert asked(landlord) == APP_AND_DATABASE
    *_, entry = record.entries(MEMBER)
    assert type(entry) is Onboarded
    assert (entry.by, entry.at, entry.how) == (WARDEN, NOW, HowOnboarded.BY_THE_COMMAND)
    assert entry.footprint() == proposed_on(record).footprint()


def test_the_features_on_are_those_passed_and_deploy_and_backups_for_what_onboarding_creates(
    run, record
):
    run()
    answer(record)
    run()
    *_, entry = record.entries(MEMBER)
    assert entry.features == (ReadyFor.UPDATE, ReadyFor.DEPLOY, ReadyFor.BACKUPS)


def test_an_app_onboarding_creates_has_deploy_off_while_something_else_is_missing(
    run, record, repository
):
    repository.files["Dockerfile"] = GitHubAnswer("Dockerfile", Read.NOT_THERE)
    run()
    answer(record)
    run()
    *_, entry = record.entries(MEMBER)
    assert ReadyFor.DEPLOY not in entry.features


def test_backups_is_on_for_a_database_onboarding_creates_beside_one_that_exists(run, record):
    text = WITH_ANOTHER_DATABASE.replace(
        f", {ANOTHER_DATABASE} = {{ cpu_millicores = 250, memory_mib = 256 }}", ""
    )
    run(text)
    answer(record)
    assert run(text).step is Step.ONBOARDED
    *_, entry = record.entries(MEMBER)
    assert entry.databases == (DATABASE, ANOTHER_DATABASE)
    assert ReadyFor.BACKUPS in entry.features


def test_a_re_run_after_onboardings_entry_adds_and_asks_nothing(run, record, landlord):
    run()
    answer(record)
    run()
    kept = record.entries(MEMBER)
    landlord.asked.clear()
    assert run().step is Step.ALREADY_ONBOARDED
    assert record.entries(MEMBER) == kept
    assert landlord.asked == []


NOT_CREATED = {
    "refused": (
        CreateAnswer(Create.REFUSED, refusal=Refusal.OVER_SHARE),
        Step.REFUSED,
        "over_share",
    ),
    "couldn't check": (
        couldnt_create("the landlord answered 502, which its contract doesn't name"),
        Step.COULDNT_CHECK,
        "the landlord answered 502",
    ),
}


@pytest.mark.parametrize(("given", "step", "why"), NOT_CREATED.values(), ids=NOT_CREATED.keys())
def test_change_manager_not_created_stops_before_the_proposal_and_says_why(
    run, record, landlord, given, step, why
):
    landlord.answers[CHANGE_MANAGER] = given
    outcome = run()
    assert outcome.step is step
    assert "Change Manager" in outcome.reason and why in outcome.reason
    assert kinds(record) == []


@pytest.mark.parametrize(("given", "step", "why"), NOT_CREATED.values(), ids=NOT_CREATED.keys())
@pytest.mark.parametrize("resource", [APP, DATABASE])
def test_a_create_not_done_records_nothing_as_onboarded_and_says_why(
    run, record, landlord, given, step, why, resource
):
    run()
    answer(record)
    landlord.answers[resource] = given
    outcome = run()
    assert outcome.step is step
    assert resource in outcome.reason and why in outcome.reason
    assert Onboarded not in kinds(record)


def test_a_refused_proposal_stops_and_asks_nothing(run, record, landlord):
    run()
    answer(record, Answer.REFUSE)
    kept = record.entries(MEMBER)
    landlord.asked.clear()
    assert run().step is Step.REFUSED_BY_THE_CLIENT
    assert record.entries(MEMBER) == kept
    assert landlord.asked == []


def test_a_database_that_exists_is_a_missing_item_and_never_passed(run, record, landlord):
    text = FOOTPRINT.replace(CREATES.split("databases = ")[1], "{}\n")
    assert run(text).step is Step.PROPOSED
    proposed = proposed_on(record)
    assert dict(proposed.readiness)[ReadyFor.BACKUPS] is CheckAnswer.COULDNT_CHECK
    [(feature, item)] = [each for each in proposed.missing if TAKING_IT_OVER in each[1].what]
    assert (feature, item.added_by) == (ReadyFor.BACKUPS, AddedBy.OUTSIDE_SDS)
    answer(record)
    landlord.asked.clear()
    assert run(text).step is Step.ONBOARDED
    assert asked(landlord) == [("app", APP)]
    *_, entry = record.entries(MEMBER)
    assert ReadyFor.BACKUPS not in entry.features


def test_a_file_whose_footprint_changed_is_proposed_again(run, record):
    run()
    answer(record, Answer.REFUSE)
    changed = FOOTPRINT.replace('"build"]', '"lint"]')
    assert run(changed).step is Step.PROPOSED
    assert kinds(record).count(OnboardingProposed) == 2


def test_checks_that_hold_a_production_secret_are_on_the_proposal_and_push_nothing(
    run, record, push
):
    assert run(HOLDS_SECRETS).step is Step.PROPOSED
    proposed = proposed_on(record)
    assert dict(proposed.readiness)[ReadyFor.UPDATE] is CheckAnswer.FAILED
    assert SECRETS_ITEM in [item.what for _, item in proposed.missing]
    assert push.asked == []


def test_a_member_onboarded_with_a_production_secret_has_update_off(run, record):
    run(HOLDS_SECRETS)
    answer(record)
    assert run(HOLDS_SECRETS).step is Step.ONBOARDED
    *_, entry = record.entries(MEMBER)
    assert ReadyFor.UPDATE not in entry.features


def test_a_changed_answer_about_the_secrets_is_proposed_again(run, record, push):
    run(HOLDS_SECRETS)
    answer(record)
    assert run().step is Step.PROPOSED
    assert len(push.asked) == 1
    assert Onboarded not in kinds(record)


def test_a_second_run_before_the_answer_pushes_no_second_branch(run, push):
    run()
    run()
    assert len(push.asked) == 1


def test_a_file_that_creates_other_resources_is_proposed_again(run, record):
    run()
    answer(record)
    without_the_app = FOOTPRINT.replace(CREATES.split("\n")[4] + "\n", "")
    assert run(without_the_app).step is Step.PROPOSED
    assert Onboarded not in kinds(record)


def test_a_proposal_made_before_isnt_made_last_again(run, record):
    run()
    run(FOOTPRINT.replace('"build"]', '"lint"]'))
    outcome = run()
    assert outcome.step is Step.REFUSED
    assert "proposed before" in outcome.reason


def test_no_github_token_is_couldnt_check_and_proposes_nothing(run, record):
    outcome = run(readers_given=None)
    assert outcome.step is Step.COULDNT_CHECK
    assert "GitHub token" in outcome.reason
    assert kinds(record) == []


class Unreadable(InMemoryMemberRecord):
    def entries(self, member):
        raise OSError("made-up-row-text")


def test_a_record_that_cant_be_read_is_couldnt_check_and_asks_nothing(run, landlord):
    outcome = run(adds_to=Unreadable())
    assert outcome.step is Step.COULDNT_CHECK
    assert outcome.reason == "the member's record couldn't be read: OSError"
    assert landlord.asked == []


class Raises:
    """A landlord whose every ask raises, with text the run never repeats."""

    def create_change_manager(self, ask):
        raise OSError("made-up-address-text")


def test_a_landlord_ask_that_raises_is_couldnt_check_named_by_its_type(run, record):
    outcome = run(landlord_given=Raises())
    assert outcome == Outcome(Step.COULDNT_CHECK, "onboarding stopped: OSError")
    assert kinds(record) == []
