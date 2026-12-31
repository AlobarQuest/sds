"""A rotation of a secret SDS makes for itself in Change Manager, through the real instance (rules
24 and 25): the client sees one for an exposure as their instance's own work, from the report on,
also while it waits beside another."""

import time
from datetime import timedelta

import pytest

from sds.change_manager.application import change_manager_application
from sds.change_manager.page_text import THE_CLIENTS_INSTANCE
from sds.change_manager.sign_in_parts import HOME_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE
from sds.identity_and_secrets.inventory import ROTATED
from sds.intake.rotation import RotationFact, a_secret_to_rotate
from sds.members_and_directives.people import Client
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import WhyRotate
from tests.change_manager.conftest import BUILD, client_of
from tests.change_manager.exposures.test_the_mark import AT
from tests.change_manager.test_pages import Page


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


@pytest.mark.parametrize("secret", ROTATED)
def test_the_client_sees_an_exposures_rotation_beside_the_one_it_waits_for(
    client, sessions, token, record, secret
):
    def rotation(why, at):
        by = Actor(ActorKind.MODULE, "a made-up module")
        fact = RotationFact(
            client="client-1", secret=secret, why=why, fact=f"made up: {why.name}", by=by, at=at
        )
        return a_secret_to_rotate(record, Client("client-1", "a made-up login"), fact).work

    works = {
        rotation(WhyRotate.PAST_ITS_AGE, AT),
        rotation(WhyRotate.EXPOSED, AT + timedelta(minutes=1)),
    }
    assert len(works) == 2
    cookie = {"Cookie": f"{SESSION_COOKIE}={sessions.begin(token, int(time.time()) + 600)}"}

    home = Page(client.get(HOME_PATH, headers=cookie).text)
    assert home.text.count(THE_CLIENTS_INSTANCE) == 2
    pages = [Page(client.get(link, headers=cookie).text).text for link in home.links]

    [exposed] = [page for page in pages if WhyRotate.EXPOSED.name in page]
    assert WhyRotate.EXPOSED.value in exposed and secret in exposed
