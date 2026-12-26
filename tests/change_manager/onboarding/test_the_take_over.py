"""An onboarding that takes over an app that already runs, on its page in Change Manager through the
real instance: what would be taken, that nothing has changed and the data stays where it is, which
backups were restored in a test, and each thing that couldn't be checked, said as that. The client's
answer names its fingerprint."""

import json
from dataclasses import replace

import pytest

from sds.change_manager import page_text
from sds.change_manager.answer_form import FINGERPRINT
from sds.change_manager.caller import Onboarding
from sds.change_manager.onboarding_pages import onboarding_shown
from sds.members_and_directives.onboarding_proposal import encoding_of
from sds.orchestrator.entries import Answer
from sds.record.samples import take_overs_proposed
from tests.change_manager.onboarding.conftest import MEMBER, PAGE, answers, posted
from tests.change_manager.test_pages import Page
from tests.record.onboarding.take_over.conftest import proposed_of

WHOLE, UNCHECKED = take_overs_proposed(MEMBER)
MARKUP = '<script>alert("x")</script>'


@pytest.fixture
def shown(client, cookie, member_record, at_decide_once):
    """The text of the page once `proposed` is on the record."""

    def show(proposed):
        member_record.add(proposed)
        response = client.get(PAGE, headers=cookie)
        assert response.status_code == 200
        return Page(response.text).text

    return show


def test_the_page_says_what_would_be_taken_over(shown):
    text = shown(WHOLE)
    for said in (
        "This app already runs. If you approve, you let SDS take it over, which means that"
        " SDS runs it from then on. Nothing has changed yet, and the app's data stays where it is.",
        "SDS's backups are of the app's databases alone. They don't cover its storage, such as"
        " uploaded files.",
        "Update: Ready. It's on once SDS has taken the app over. Until then, it stays"
        " as it is now.",
        "The app Example shop Where",
        "Where its code comes from example-owner/example-app, from the branch of its code"
        " called main",
        "Its domains https://app.example.test",
        "Its settings, by name only CACHE_URL, DATABASE_URL, OLD_DB_HOST",
        "Volume uploads, which the app sees at /app/uploads",
        "File, which the app sees at /app/app.conf, on the server at /data/app.conf",
        "database-resource-1: PostgreSQL. Version: 16.4. Its"
        " backup was restored in a test, and every table had all its rows.",
        "cache.example.test, named by CACHE_URL",
        "Which database these settings point to, if any, couldn't be checked: OLD_DB_HOST.",
        "ab" * 32,
        str(WHOLE.fingerprint),
    ):
        assert said in text


def test_each_part_that_couldnt_be_checked_is_on_the_page_with_why(shown):
    text = shown(UNCHECKED)
    why = "Couldn't be checked: the hosting answered 502."
    for said in (
        f"The app {why} the hosting knows it by the id app-uuid-1",
        f"Where its code comes from {why}",
        f"Its domains {why}",
        f"Its settings, by name only {why}",
        f"Its storage {why}",
        f"Version: {why} Whether its backup restores couldn't be checked: the database couldn't be"
        " read, so it isn't backed up.",
        "Couldn't be checked, since the app's settings couldn't be read.",
    ):
        assert said in text
    assert "was restored in a test" not in text


def test_a_takeover_never_says_a_feature_is_on_once_approved(shown):
    assert page_text.ON_ONCE_APPROVED not in shown(WHOLE)


def test_a_host_that_couldnt_be_checked_is_never_shown_as_none(shown):
    content = json.loads(encoding_of(WHOLE.content()))
    content["take_over"]["other_database_hosts"] = []
    text = shown(replace(proposed_of(content), member=MEMBER))
    assert "which SDS wouldn't take Which database these settings point to, if any," in text


def test_a_backup_that_failed_its_test_restore_says_so(shown):
    content = json.loads(encoding_of(WHOLE.content()))
    content["take_over"]["databases"][0]["backup"] = {
        "answer": "failed",
        "reason": "shop.orders has 1 rows, not 2",
    }
    failed = replace(proposed_of(content), member=MEMBER)
    text = shown(failed)
    assert "Its backup failed a test restore: shop.orders has 1 rows, not 2." in text


def test_an_onboarding_that_takes_nothing_over_says_nothing_of_it(shown):
    text = shown(replace(WHOLE, take_over=None))
    assert "take over" not in text
    assert "storage" not in text
    assert page_text.ON_ONCE_APPROVED in text


def test_the_clients_answer_names_the_fingerprint_of_the_takeover_shown(
    client, cookie, member_record, shown
):
    shown(WHOLE)
    [form] = Page(client.get(PAGE, headers=cookie).text).answer_forms()
    [given] = [each["value"] for each in form["inputs"] if each["name"] == FINGERPRINT]
    assert given == str(WHOLE.fingerprint)
    assert posted(client, cookie, given).status_code == 303
    [approval] = answers(member_record)
    assert (approval.fingerprint, approval.answer) == (WHOLE.fingerprint, Answer.APPROVE)


def texts_at(value, at=()):
    """The place of each text in `value`, at any depth."""
    if isinstance(value, str):
        yield at
    elif isinstance(value, dict | list):
        items = value.items() if isinstance(value, dict) else enumerate(value)
        for key, held in items:
            yield from texts_at(held, (*at, key))


@pytest.mark.parametrize(
    ("proposed", "at"),
    [
        (proposed, at)
        for proposed in (WHOLE, UNCHECKED)
        for at in texts_at(proposed.content()["take_over"])
    ],
    ids=lambda given: str(given) if type(given) is tuple else "",
)
def test_markup_in_any_text_of_a_takeover_is_escaped(proposed, at):
    """The page takes content the record would refuse too, such as this setting's name."""
    content = json.loads(encoding_of(proposed.content()))
    held = content["take_over"]
    for part in at[:-1]:
        held = held[part]
    held[at[-1]] = MARKUP
    onboarding = Onboarding(
        member=MEMBER.name, encoding=encoding_of(content), answer=None, may_answer=True
    )
    said = onboarding_shown(onboarding)
    assert "<script" not in said
    assert "&lt;script&gt;" in said
