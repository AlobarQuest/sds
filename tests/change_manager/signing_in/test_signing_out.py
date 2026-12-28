"""Signing out ends Change Manager's sessions first, then, where the setting names the login
service's end-session address, takes the browser there by a page that moves on by itself. No page
claims that the login service's session has ended, and no token goes anywhere."""

import dataclasses

import pytest

from sds.change_manager.application import change_manager_application
from tests.change_manager.conftest import BUILD, client_of
from tests.change_manager.signing_in.conftest import CLIENTS, DOORS, WARDENS, Person, is_a_page
from tests.identity_and_secrets.conftest import LOGIN_HOST

END_SESSION = f"https://{LOGIN_HOST}/application/o/made-up/end-session/"


@pytest.fixture
def person_whose_sign_out_goes_on(
    parts, pending, sessions, caller, wardens, login_service, made_up_login_service
):
    application = change_manager_application(
        BUILD,
        sign_in_parts=dataclasses.replace(parts, end_session_address=END_SESSION),
        pending=pending,
        sessions=sessions,
        caller=caller,
        wardens=wardens,
    )
    return Person(client_of(application), login_service, made_up_login_service)


@DOORS
def test_without_the_setting_the_page_says_the_login_service_may_still_be_signed_in(
    person, sessions, wardens_sessions, door
):
    person.signs_in(door)
    response = person.post("/sign-out")
    page = is_a_page(response, 200)
    assert "You're signed out of Change Manager" in page.text
    assert "The login service may still be signed in" in page.text
    assert list(page.links) == [door.start]
    assert "refresh" not in response.headers
    assert (len(sessions), len(wardens_sessions)) == (0, 0)
    assert door.session not in person.cookies


@DOORS
def test_with_the_setting_the_page_moves_on_to_the_login_service_and_links_there(
    person_whose_sign_out_goes_on, sessions, wardens_sessions, door
):
    person = person_whose_sign_out_goes_on
    person.signs_in(door)
    response = person.post("/sign-out")
    page = is_a_page(response, 200)
    seconds, _, address = response.headers["refresh"].partition(";url=")
    assert int(seconds) > 0
    assert address == END_SESSION
    assert list(page.links) == [END_SESSION, door.start]
    # A redirect after a form's post is what the pages' own policy can stop.
    assert "location" not in response.headers
    assert "form-action 'self'" in response.headers["content-security-policy"]
    assert "SDS can't see whether" in page.text
    assert (len(sessions), len(wardens_sessions)) == (0, 0)


def test_a_browser_signed_in_both_ways_is_signed_out_of_both(person, sessions, wardens_sessions):
    person.signs_in(CLIENTS)
    person.signs_in(WARDENS)
    page = is_a_page(person.post("/sign-out"), 200)
    assert list(page.links) == [CLIENTS.start, WARDENS.start]
    assert (len(sessions), len(wardens_sessions)) == (0, 0)


def test_no_token_or_session_goes_to_the_login_service_or_the_page(
    person_whose_sign_out_goes_on, sessions
):
    person = person_whose_sign_out_goes_on
    person.signs_in(CLIENTS)
    session = person.cookies[CLIENTS.session]
    token = sessions.token_of(session).reveal()
    response = person.post("/sign-out")
    everything = response.text + str(response.headers)
    assert token not in everything and session not in everything
    assert "id_token_hint" not in everything
