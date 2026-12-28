"""What an onboarding says it creates, what couldn't be read, and the one it replaces, from the
command to the client's page. Each is part of what the client approves. What couldn't be read, or
why, never makes a new onboarding of the same facts."""

from dataclasses import replace

import pytest

from sds.change_manager.onboarding_pages import onboarding_shown
from sds.change_manager.page_text import ONBOARDING_REPLACES, REPLACED_FINGERPRINT
from sds.change_manager.reading import one_onboarding_of
from sds.instance.web.record_reply import onboarding_reply
from sds.members_and_directives.onboard import PROPOSED_BEFORE, Step
from sds.members_and_directives.onboarding_proposal import (
    AppToCreate,
    DatabaseToCreate,
    ToCreate,
)
from sds.members_and_directives.readiness import ReadyFor, Unread
from sds.members_and_directives.readiness_checks import HTTPS, NOT_YET
from sds.members_and_directives.update_readiness import LOCK_FILE_ITEM
from sds.modules.github.answers import GitHubAnswer, Read
from sds.orchestrator.entries import Answer
from sds.record.onboarding_approval import latest_proposed
from sds.record.onboarding_entries import OnboardingProposed
from sds.record.onboarding_in_force import in_force
from sds.record.onboardings import ShownOnboarding
from tests.change_manager.test_pages import Page
from tests.members_and_directives.onboarding.conftest import (
    ANOTHER_DATABASE,
    DATABASE,
    FOOTPRINT,
    MEMBER,
    MOVED,
    NO_CREATES,
    WITH_ANOTHER_DATABASE,
    answer,
)
from tests.members_and_directives.readiness.conftest import couldnt

APPS_LIMITS = 'branch = "main", port = 3000, cpu_millicores = 500, memory_mib = 256'
DATABASES_LIMITS = "cpu_millicores = 250, memory_mib = 256"


def last(record) -> OnboardingProposed:
    proposed = latest_proposed(record.entries(MEMBER))
    assert proposed is not None
    return proposed


def proposals(record):
    return [each for each in record.entries(MEMBER) if type(each) is OnboardingProposed]


def page(record):
    """The onboarding proposed last as the client's page shows it, by way of the instance's reply
    and Change Manager's check of it."""
    proposed = last(record)
    reply = onboarding_reply(ShownOnboarding(proposed=proposed, answer=None))
    onboarding = one_onboarding_of(reply, proposed.member.name)
    return Page(onboarding_shown(onboarding)).text


def as_written_before(record):
    """The onboarding proposed last, as a release that didn't write its three parts wrote it."""
    record.kept[-1] = replace(record.kept[-1], creates=None, unread=None, replaces=None)


def refuses(run, record, text=FOOTPRINT):
    assert run(text).step is Step.PROPOSED
    answer(record, Answer.REFUSE)


def comes_in_force(run, record, text=FOOTPRINT):
    assert run(text).step is Step.PROPOSED
    answer(record)
    assert run(text).step is Step.ONBOARDED


def test_it_says_the_branch_port_and_limits_of_what_this_run_creates(run, record):
    run()
    assert last(record).creates == ToCreate(
        app=AppToCreate(branch="main", port=3000, cpu_millicores=500, memory_mib=256),
        databases=(DatabaseToCreate(name=DATABASE, cpu_millicores=250, memory_mib=256),),
    )
    text = page(record)
    assert "from the branch of its code called main, answering on port 3000" in text
    assert "with at most 0.5 of a processor's time" in text
    assert f"Database {DATABASE}, with at most 0.25 of a processor's time" in text


def test_a_correction_says_it_creates_only_what_isnt_there_yet(run, onboarded, record):
    run(WITH_ANOTHER_DATABASE)
    creates = last(record).creates
    assert creates is not None
    assert (creates.app, [each.name for each in creates.databases]) == (None, [ANOTHER_DATABASE])


def test_a_correction_that_creates_nothing_says_so(run, onboarded, record):
    run(MOVED)
    assert last(record).creates == ToCreate(app=None, databases=())
    assert "Nothing is created." in page(record)


def test_the_order_of_the_files_creates_isnt_part_of_whats_approved(run, record):
    run(WITH_ANOTHER_DATABASE)
    answer(record)
    one, other = (
        f"{name} = {{ cpu_millicores = 250, memory_mib = 256 }}"
        for name in (DATABASE, ANOTHER_DATABASE)
    )
    turned = WITH_ANOTHER_DATABASE.replace(f"{one}, {other}", f"{other}, {one}")
    assert turned != WITH_ANOTHER_DATABASE
    assert run(turned).step is Step.ONBOARDED


CHANGES = {
    "the branch": (APPS_LIMITS, 'branch = "main"', 'branch = "next"', "code called next"),
    "the port": (APPS_LIMITS, "port = 3000", "port = 3001", "on port 3001"),
    "the app's CPU": (APPS_LIMITS, "= 500", "= 501", "at most 0.501 of"),
    "the app's memory": (APPS_LIMITS, "= 256", "= 257", "257 MiB"),
    "a database's CPU": (DATABASES_LIMITS, "= 250", "= 251", "at most 0.251 of"),
    "a database's memory": (DATABASES_LIMITS, "= 256", "= 257", "257 MiB"),
}


@pytest.mark.parametrize(("table", "was", "now", "shown"), CHANGES.values(), ids=list(CHANGES))
@pytest.mark.parametrize("given", [None, Answer.APPROVE, Answer.REFUSE], ids=str)
def test_one_of_them_changed_is_proposed_again_and_created_only_once_approved(
    run, record, landlord, table, was, now, shown, given
):
    changed = FOOTPRINT.replace(table, table.replace(was, now))
    run()
    before = last(record).fingerprint
    if given is not None:
        answer(record, given)
    landlord.asked.clear()
    assert run(changed).step is Step.PROPOSED
    assert last(record).fingerprint != before
    assert shown in page(record)
    assert run(changed).step is Step.AWAITING
    assert {kind for kind, _ in landlord.asked} == {"change manager"}
    landlord.asked.clear()
    answer(record)
    assert run(changed).step is Step.ONBOARDED
    creates = last(record).creates
    assert creates is not None and creates.app is not None
    [(_, database), (_, app)] = landlord.asked
    [approved] = creates.databases
    assert (database.resource, database.cpu_millicores, database.memory_mib) == (
        approved.name,
        approved.cpu_millicores,
        approved.memory_mib,
    )
    assert (app.branch, app.port, app.cpu_millicores, app.memory_mib) == (
        creates.app.branch,
        creates.app.port,
        creates.app.cpu_millicores,
        creates.app.memory_mib,
    )


def test_it_says_what_couldnt_be_read_and_why(run, record, repository):
    repository.protected = couldnt("the protection of made-up-branch", status=403)
    run()
    unread = last(record).unread
    assert unread is not None
    assert (ReadyFor.DEPLOY, Unread(HTTPS, NOT_YET)) in unread
    protection = Unread("the default branch's protection", "GitHub answered 403", 403)
    assert (ReadyFor.UPDATE, protection) in unread
    text = page(record)
    assert f"SDS couldn't read {HTTPS}: {NOT_YET}" in text
    assert "couldn't read the default branch's protection: GitHub answered 403" in text


def test_with_everything_read_nothing_is_unread(run, record):
    head, _, creates = NO_CREATES.partition("[creates]")
    text = head.partition("[deploys]")[0].replace(f'databases = ["{DATABASE}"]\n', "")
    run(f"{text}[creates]{creates}")
    assert last(record).unread == ()


def lacks_its_manifest(repository, status, commit="a" * 40):
    """Update is off, for a manifest that isn't there, and the lock file can't be read."""
    repository.manifest = GitHubAnswer("the manifest", Read.NOT_THERE)
    repository.locked = couldnt(
        f"the versions locked at {commit}", status, reason=f"GitHub answered {status}"
    )


@pytest.mark.parametrize("given", [Answer.REFUSE, None], ids=str)
def test_the_same_item_unread_for_another_reason_isnt_proposed_again(
    run, onboarded, record, repository, given
):
    lacks_its_manifest(repository, 502)
    assert run().step is Step.PROPOSED
    assert (ReadyFor.UPDATE, Unread(LOCK_FILE_ITEM, "GitHub answered 502", 502)) in (
        last(record).unread or ()
    )
    if given is not None:
        answer(record, given)
    kept = record.entries(MEMBER)
    lacks_its_manifest(repository, 503, commit="b" * 40)
    assert run().step is (Step.AWAITING if given is None else Step.REFUSED_BY_THE_CLIENT)
    assert record.entries(MEMBER) == kept


def test_a_read_that_fails_now_and_then_never_asks_again_what_was_refused(
    run, onboarded, record, repository
):
    """Update stays off, for the same manifest that isn't there, whatever else can be read."""
    lacks_its_manifest(repository, 502)
    refuses(run, record)
    kept = record.entries(MEMBER)
    for locked in (None, couldnt("the versions locked", 502)):
        repository.locked = locked
        assert run().step is Step.REFUSED_BY_THE_CLIENT
    assert record.entries(MEMBER) == kept


def test_something_refused_as_missing_that_cant_be_read_now_isnt_asked_again(
    run, onboarded, record, repository
):
    """A read that fails leaves the lock file unread, not there again."""
    repository.manifest = repository.locked = GitHubAnswer("a file", Read.NOT_THERE)
    refuses(run, record)
    kept = record.entries(MEMBER)
    lacks_its_manifest(repository, 502)
    outcome = run()
    assert (outcome.step, "Update" in outcome.reason) == (Step.COULDNT_CHECK, True)
    assert record.entries(MEMBER) == kept
    repository.locked = None
    assert run().step is Step.PROPOSED


def test_a_refusal_holds_after_another_onboarding_was_proposed(run, onboarded, record, repository):
    lacks_its_manifest(repository, 502)
    refuses(run, record)
    repository.manifest, repository.locked = type(repository)().manifest, None
    refuses(run, record, MOVED)
    lacks_its_manifest(repository, 503)
    kept = record.entries(MEMBER)
    outcome = run()
    assert (outcome.step, outcome.reason) == (Step.REFUSED, PROPOSED_BEFORE)
    assert record.entries(MEMBER) == kept


def test_a_correction_names_the_onboarding_in_force_not_the_one_proposed_last(
    run, onboarded, record
):
    first = last(record)
    assert first.replaces is None
    refuses(run, record, MOVED)
    run(WITH_ANOTHER_DATABASE)
    assert last(record).replaces == first.fingerprint
    text = page(record)
    assert ONBOARDING_REPLACES in text
    assert f"{REPLACED_FINGERPRINT}: {first.fingerprint}" in text


def test_a_member_is_corrected_back_to_an_earlier_footprint(run, onboarded, record, landlord):
    for text, host in (
        (MOVED, "new.example.test"),
        (FOOTPRINT, "app.example.test"),
        (MOVED, "new.example.test"),
    ):
        comes_in_force(run, record, text)
        force = in_force(record.entries(MEMBER))
        assert force is not None and force.onboarded.deploys is not None
        assert force.onboarded.deploys.health_host == host
        assert run(text).step is Step.ALREADY_ONBOARDED
    assert len({each.name for each in proposals(record)}) == 4
    assert landlord.asked == []


def test_a_step_back_refused_isnt_proposed_again(run, onboarded, record):
    comes_in_force(run, record, MOVED)
    refuses(run, record)
    assert run().step is Step.REFUSED_BY_THE_CLIENT


@pytest.mark.parametrize("given", [None, Answer.APPROVE], ids=str)
def test_one_written_before_that_creates_something_is_proposed_again_to_say_what(
    run, record, landlord, given
):
    run()
    as_written_before(record)
    if given is not None:
        answer(record, given)
    landlord.asked.clear()
    assert run().step is Step.PROPOSED
    assert {kind for kind, _ in landlord.asked} == {"change manager"}
    assert "on port 3000" in page(record)


def test_one_written_before_and_refused_stays_refused(run, record):
    run()
    as_written_before(record)
    answer(record, Answer.REFUSE)
    assert run().step is Step.REFUSED_BY_THE_CLIENT


def test_readiness_refused_before_these_parts_were_written_stays_refused(
    run, onboarded, record, repository
):
    lacks_its_manifest(repository, 502)
    run()
    as_written_before(record)
    answer(record, Answer.REFUSE)
    kept = record.entries(MEMBER)
    assert run().step is Step.REFUSED_BY_THE_CLIENT
    assert record.entries(MEMBER) == kept


def test_one_written_before_that_creates_nothing_comes_in_force_once_approved(
    run, onboarded, record
):
    run(MOVED)
    as_written_before(record)
    assert run(MOVED).step is Step.AWAITING
    answer(record)
    assert run(MOVED).step is Step.ONBOARDED


def test_a_member_is_corrected_back_to_one_written_before(run, record):
    run(NO_CREATES)
    as_written_before(record)
    answer(record)
    assert run(NO_CREATES).step is Step.ONBOARDED
    moved = NO_CREATES.replace('health_host = "app.', 'health_host = "new.')
    comes_in_force(run, record, moved)
    comes_in_force(run, record, NO_CREATES)
