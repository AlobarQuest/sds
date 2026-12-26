"""An onboarding's page in Change Manager, through the real instance (D-174): the client's home
lists it, its page shows the footprint in plain words, what's missing, and each feature's
readiness, from its content alone, and its form posts the client's answer, which the instance
records as the client's, tied to the fingerprint shown. A fingerprint that isn't the onboarding's
sends nothing."""

import json
from dataclasses import replace

import pytest

from sds.change_manager.answer_form import FINGERPRINT
from sds.change_manager.caller import Onboarding
from sds.change_manager.onboarding_pages import onboarding_shown
from sds.change_manager.sign_in_parts import HOME_PATH
from sds.checks.result import Answer as CheckAnswer
from sds.members_and_directives.onboarding_proposal import encoding_of as onboarding_encoding_of
from sds.members_and_directives.readiness import (
    ADDRESSES_ITEM,
    AddedBy,
    Missing,
    ReadyFor,
    database_item,
    existing_item,
)
from sds.orchestrator.entries import Answer
from sds.record.onboarding_in_force import features_once_created
from sds.record.samples import (
    approval_of,
    onboarded,
    onboarding_correction,
    onboarding_proposed,
)
from tests.change_manager.onboarding.conftest import MEMBER, PAGE, answers, posted
from tests.change_manager.test_pages import Page
from tests.decide.conftest import WHO_ANSWERED


@pytest.fixture
def proposed(member_record):
    proposed = onboarding_proposed(MEMBER)
    member_record.add(proposed)
    return proposed


def test_the_home_page_links_the_onboarding_waiting_for_an_answer(
    client, cookie, proposed, at_decide_once
):
    page = Page(client.get(HOME_PATH, headers=cookie).text)
    assert PAGE in page.links
    assert "Onboarding: member-1 . Waiting for your answer." in page.text


def test_the_page_shows_the_footprint_in_plain_words_from_its_content(
    client, cookie, proposed, at_decide_once
):
    response = client.get(PAGE, headers=cookie)
    assert response.status_code == 200
    text = Page(response.text).text
    for said in (
        "Its GitHub repository example-owner/example-app",
        "It uses npm, a public source of code Yes",
        "Commands SDS may run test, build",
        "Its databases None",
        "App app-resource-1. It says which version it runs at app.example.test/commit.",
        "Its migrations, which change how its databases are laid out None",
        "Deploy: a health address. It's added outside SDS.",
        "Update: Ready. It's on once you approve.",
        "Deploy: Not ready. It's off.",
        "Backups: Couldn't be checked. It's off.",
        str(proposed.fingerprint),
    ):
        assert said in text


def test_the_page_shows_what_is_created_why_an_item_couldnt_be_checked_and_what_it_replaces(
    client, cookie, member_record, at_decide_once
):
    member_record.add(onboarding_correction(MEMBER))
    text = Page(client.get(PAGE, headers=cookie).text).text
    for said in (
        "What's created once you approve",
        "App app-resource-1, from the branch of its code called main, answering on port 3000, "
        "with at most 0.5 of a processor's time and 256 MiB of memory.",
        "Database database-resource-1, "
        "with at most 0.25 of a processor's time and 512 MiB of memory.",
        "SDS couldn't read the landlord's list: the landlord didn't answer",
        "It replaces the onboarding you approved before.",
        f"Fingerprint of the onboarding it replaces: {onboarding_proposed(MEMBER).fingerprint}",
    ):
        assert said in text


def test_the_page_says_which_features_come_on_and_names_each_database_not_backed_up(
    client, cookie, member_record, at_decide_once
):
    """A created app whose addresses can't be read yet, and two databases, one of which exists."""
    entry = replace(onboarded(MEMBER), databases=("db-1", "db-2"))
    addresses = Missing(ADDRESSES_ITEM, AddedBy.ONBOARDING)
    exists = Missing(existing_item(database_item("db-2")), AddedBy.OUTSIDE_SDS)
    proposed = replace(
        approval_of(entry)[0],
        missing=((ReadyFor.DEPLOY, addresses), (ReadyFor.BACKUPS, exists)),
        readiness=(
            (ReadyFor.UPDATE, CheckAnswer.FAILED),
            (ReadyFor.DEPLOY, CheckAnswer.COULDNT_CHECK),
            (ReadyFor.BACKUPS, CheckAnswer.COULDNT_CHECK),
        ),
    )
    member_record.add(proposed)
    text = Page(client.get(PAGE, headers=cookie).text).text
    for said in (
        "Update: Not ready. It's off.",
        "Deploy: Couldn't be checked. It's on once you approve.",
        "Backups: Couldn't be checked. It's on once you approve.",
        "hasn't taken it over: db-2.",
    ):
        assert said in text
    assert features_once_created(proposed) == (ReadyFor.DEPLOY, ReadyFor.BACKUPS)


def test_databases_that_arent_names_are_shown_as_they_are():
    content = json.loads(json.dumps(onboarding_proposed(MEMBER).content()))
    content["footprint"]["databases"] = 7
    encoding = onboarding_encoding_of(content)
    shown = onboarding_shown(
        Onboarding(member=MEMBER.name, encoding=encoding, answer=None, may_answer=True)
    )
    assert "<dd>7</dd>" in shown


def test_an_onboarding_that_doesnt_say_what_it_creates_shows_no_such_part(
    client, cookie, member_record, at_decide_once
):
    """One written before these parts were."""
    before = replace(onboarding_proposed(MEMBER), creates=None, unread=None, replaces=None)
    member_record.add(before)
    text = Page(client.get(PAGE, headers=cookie).text).text
    assert "What's created once you approve" not in text
    assert "It replaces" not in text


def test_the_form_posts_the_clients_approval_which_is_recorded_as_theirs(
    client, cookie, proposed, member_record, at_decide_once
):
    [form] = Page(client.get(PAGE, headers=cookie).text).answer_forms()
    [shown] = [given["value"] for given in form["inputs"] if given["name"] == FINGERPRINT]
    assert shown == str(proposed.fingerprint)
    response = posted(client, cookie, shown)
    assert (response.status_code, response.headers["location"]) == (303, PAGE)
    [approval] = answers(member_record)
    assert (approval.by, approval.fingerprint, approval.answer) == (
        WHO_ANSWERED,
        proposed.fingerprint,
        Answer.APPROVE,
    )
    page = Page(client.get(PAGE, headers=cookie).text)
    assert page.answer_forms() == []
    assert "You approved this onboarding." in page.text


def test_a_fingerprint_that_isnt_the_onboardings_is_a_409_and_sends_nothing(
    client, cookie, proposed, member_record, at_decide_once
):
    response = posted(client, cookie, "sha256:" + "0" * 64)
    assert response.status_code == 409
    assert answers(member_record) == []


def test_a_member_with_no_onboarding_is_a_404(client, cookie, at_decide_once):
    assert client.get(PAGE, headers=cookie).status_code == 404
