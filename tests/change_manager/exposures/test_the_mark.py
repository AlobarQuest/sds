"""An exposed credential SDS can't rotate in Change Manager, through the real instance (rule 24):
the client's home shows it with how many times it was raised and a form to mark it rotated; the form
posts the mark, which the instance records as the client's, and the home then says who marked it."""

import time
from datetime import UTC, datetime
from urllib.parse import urlencode

import pytest

from sds.change_manager.application import change_manager_application
from sds.change_manager.exposure_pages import EXPOSURE, MARK_PATH
from sds.change_manager.page_text import EXPOSED_THE_WARDENS
from sds.change_manager.sign_in_parts import HOME_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE
from sds.identity_and_secrets.inventory import LANDLORD_CREDENTIAL
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.exposures import Exposed, MarkedRotated, ToldOfExposure, exposure_work
from sds.orchestrator.stages import Stage
from tests.change_manager.conftest import BUILD, CHANGE_MANAGER_BASE, client_of
from tests.change_manager.test_pages import Page
from tests.decide.conftest import WHO_ANSWERED

WORK = exposure_work("client-1", "found in a made-up log")
AT = datetime(2026, 12, 18, 9, tzinfo=UTC)
STAGE = {"work": WORK, "stage": Stage.INTAKE, "round": 1, "at": AT}
FORM = "application/x-www-form-urlencoded"


@pytest.fixture
def exposed(record):
    record.add(
        Exposed(
            **STAGE,
            by=Actor(ActorKind.MODULE, "the secret store module"),
            client="client-1",
            secret="model_secret",
            fact="found in a made-up log",
            member="member-1",
        )
    )
    record.add(
        ToldOfExposure(
            **STAGE, by=Actor(ActorKind.INSTANCE, "instance-made-up"), number=1, warden=True
        )
    )


@pytest.fixture
def client(parts, pending, sessions, real_caller, wardens):
    return client_of(
        change_manager_application(
            BUILD,
            sign_in_parts=parts,
            pending=pending,
            sessions=sessions,
            caller=real_caller,
            wardens=wardens,
        )
    )


@pytest.fixture
def cookie(sessions, token):
    session = sessions.begin(token, int(time.time()) + 600)
    return {"Cookie": f"{SESSION_COOKIE}={session}"}


def posted(client, cookie, work):
    headers = {**cookie, "Origin": CHANGE_MANAGER_BASE, "Content-Type": FORM}
    return client.post(MARK_PATH, content=urlencode({EXPOSURE: work}).encode(), headers=headers)


def marks(record):
    return [entry for entry in record.kept if type(entry) is MarkedRotated]


def test_the_home_page_shows_the_exposed_credential_and_its_form(client, cookie, exposed):
    page = Page(client.get(HOME_PATH, headers=cookie).text)

    assert (
        "model_secret (for the member member-1) is exposed, so someone else may know it."
        in page.text
    )
    assert "Times raised: 1." in page.text
    [form] = [form for form in page.answer_forms() if form["action"] == MARK_PATH]
    assert [(given["name"], given["value"]) for given in form["inputs"]] == [(EXPOSURE, WORK)]


def test_the_home_page_says_that_only_app_wardens_can_rotate_a_secret_of_theirs(
    client, cookie, record
):
    record.add(
        Exposed(
            **STAGE,
            by=Actor(ActorKind.MODULE, "the made-up command"),
            client="client-1",
            secret=LANDLORD_CREDENTIAL,
            fact="found in a made-up log",
        )
    )

    page = Page(client.get(HOME_PATH, headers=cookie).text)
    assert f"{LANDLORD_CREDENTIAL} {EXPOSED_THE_WARDENS}" in page.text
    assert [form for form in page.answer_forms() if form["action"] == MARK_PATH]


def test_the_form_posts_the_clients_mark_which_is_recorded_as_theirs(
    client, cookie, exposed, record
):
    response = posted(client, cookie, WORK)

    assert (response.status_code, response.headers["location"]) == (303, HOME_PATH)
    [mark] = marks(record)
    assert mark.by == WHO_ANSWERED
    page = Page(client.get(HOME_PATH, headers=cookie).text)
    assert f"Marked rotated by {WHO_ANSWERED.name}." in page.text
    assert [form for form in page.answer_forms() if form["action"] == MARK_PATH] == []


def test_a_name_the_read_doesnt_give_is_a_404_and_sends_nothing(client, cookie, exposed, record):
    response = posted(client, cookie, exposure_work("client-1", "never reported"))

    assert response.status_code == 404
    assert marks(record) == []


def test_another_origin_is_a_403_that_sends_nothing(client, cookie, exposed, record):
    headers = {**cookie, "Origin": "https://elsewhere.example.test", "Content-Type": FORM}
    response = client.post(MARK_PATH, content=urlencode({EXPOSURE: WORK}).encode(), headers=headers)

    assert response.status_code == 403
    assert marks(record) == []
