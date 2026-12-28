"""Every error a person can meet at Change Manager is a page in plain words, with a way back and the
request's id behind a closed control. The paths that machines read keep their JSON."""

import dataclasses

import pytest

from sds.change_manager.application import change_manager_application
from sds.change_manager.sign_in_parts import FIXED_PATHS, LIVE_PATH, VERSION_PATH
from tests.change_manager.conftest import BUILD, WrongShape, client_of, failing_change_manager
from tests.change_manager.signing_in.conftest import (
    CLIENTS,
    DOORS,
    WARDENS,
    Person,
    is_an_error_page,
)

CREDENTIAL_CHECK = "/health/credential"


@DOORS
def test_a_refused_callback_is_a_page_that_links_to_the_same_sign_in(person, door):
    response = person.comes_back(door, state="another")
    page = is_an_error_page(response, 403)
    assert "Your sign-in wasn't accepted" in page.text
    assert list(page.links) == [door.start]
    assert response.headers["referrer-policy"] == "no-referrer"


@DOORS
def test_a_callback_that_couldnt_check_is_a_page_that_never_says_refused(person, door):
    page = is_an_error_page(person.comes_back(door, reply=(500, b"")), 503)
    assert "couldn't check your sign-in" in page.text
    assert "wasn't accepted" not in page.text
    assert list(page.links) == [door.start]


@DOORS
def test_a_sign_out_from_another_origin_is_a_page_that_says_nobody_was_signed_out(person, door):
    person.signs_in(door)
    response = person.post("/sign-out", Origin="https://elsewhere.example.test")
    page = is_an_error_page(response, 403)
    assert "nobody was signed out" in page.text
    assert set(page.links) == {door.home, door.start}
    assert door.session in person.cookies


@pytest.mark.parametrize(
    ("method", "path", "status", "said", "door"),
    [
        ("GET", "/nothing-here", 404, "no page at this address", CLIENTS),
        ("GET", "/works", 404, "no page at this address", CLIENTS),
        ("GET", "/warden/nothing-here", 404, "no page at this address", WARDENS),
        ("GET", "/wardens", 404, "no page at this address", CLIENTS),
        ("GET", "/sign-out", 405, "nothing was done", CLIENTS),
        ("GET", "/directives/change", 405, "nothing was done", CLIENTS),
        ("POST", "/warden", 405, "nothing was done", WARDENS),
    ],
)
def test_an_address_with_no_page_or_no_such_use_is_a_page(person, method, path, status, said, door):
    response = getattr(person, method.lower())(path)
    page = is_an_error_page(response, status)
    assert said in page.text
    assert set(page.links) == {door.home, door.start}
    assert ("allow" in response.headers) is (status == 405)


@DOORS
def test_an_error_nothing_answers_is_a_page_that_cant_tell_what_was_recorded(
    parts, pending, sessions, caller, wardens, login_service, made_up_login_service, door
):
    wrong = WrongShape()
    application = change_manager_application(
        BUILD,
        sign_in_parts=dataclasses.replace(parts, outbound=wrong),
        pending=pending,
        sessions=sessions,
        caller=caller,
        wardens=dataclasses.replace(
            wardens, parts=dataclasses.replace(wardens.parts, outbound=wrong)
        ),
    )
    person = Person(client_of(application), login_service, made_up_login_service)
    page = is_an_error_page(person.comes_back(door), 500)
    assert "Something went wrong" in page.text
    assert "can't tell whether it was recorded" in page.text
    assert "made-up wrong shape" not in page.text + " ".join(page.detail)
    assert set(page.links) == {door.home, door.start}


def test_a_request_a_route_refuses_as_invalid_is_a_page():
    # None of Change Manager's own routes declares a field, so this one stands in for one that does.
    application = failing_change_manager("unused")

    @application.get("/made-up")
    def made_up(number: int) -> int:
        return number

    page = is_an_error_page(client_of(application).get("/made-up?number=zz-typed"), 422)
    assert "nothing was done" in page.text
    assert "zz-typed" not in page.text


@pytest.mark.parametrize("path", [LIVE_PATH, VERSION_PATH, CREDENTIAL_CHECK])
def test_a_path_machines_read_answers_a_wrong_method_in_json(change_manager, path):
    assert path in FIXED_PATHS
    response = change_manager.post(path)
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_an_unknown_health_path_answers_in_json(change_manager):
    response = change_manager.get("/health/ready")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
