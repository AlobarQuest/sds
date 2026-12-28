"""Signing in returns to where the person was: the page's own link carries its address, the sealed
sign-in keeps it, and the login service is never told it."""

import json

import pytest

from sds.instance.web import wire
from sds.intake.answers import Refusal
from tests.change_manager.signing_in.conftest import CLIENTS, DOORS, WARDENS, is_a_page

PAGES = [
    (CLIENTS, "/works/made-up-1", 401),
    (CLIENTS, "/works/a%2Fb%20%3Fc%23%22d%C3%A9", 401),
    (CLIENTS, "/onboarding/member-1", 401),
    (CLIENTS, "/directives", 401),
    (WARDENS, "/warden", 200),
    (WARDENS, "/warden/works/made-up-1", 200),
    (WARDENS, "/warden/onboarding/member-1", 200),
    (WARDENS, "/warden/directives", 200),
]


@pytest.mark.parametrize(("door", "path", "status"), PAGES)
def test_each_pages_link_signs_in_and_comes_back_to_it(person, door, path, status):
    page = is_a_page(person.get(path), status)
    [link] = page.links
    assert link.startswith(door.start)
    assert person.signs_in(door, link) == path


def test_every_page_change_manager_has_can_be_returned_to(change_manager, person):
    names = {"{work:path}": "made-up-1", "{member:path}": "member-1"}
    shown = {path for _door, path, _status in PAGES} | {"/"}
    routes = [
        route
        for included in change_manager.app.routes
        for route in included.original_router.routes
        if "GET" in route.methods
    ]
    for route in routes:
        path = route.path
        for name, value in names.items():
            path = path.replace(name, value)
        machines = path.startswith("/health") or path == "/version"
        signs_in = path in {CLIENTS.start, WARDENS.start, CLIENTS.callback, WARDENS.callback}
        assert machines or signs_in or path in shown, path


def test_a_sign_in_that_was_refused_keeps_the_address_for_the_next_try(person):
    refused = person.comes_back(CLIENTS, "/sign-in?back=/directives", reply=(500, b""))
    [link] = is_a_page(refused, 503).links
    assert person.signs_in(CLIENTS, link) == "/directives"


def test_a_page_whose_login_the_instance_refused_can_be_returned_to(person, instance):
    person.signs_in(CLIENTS)
    refused = {wire.TAKEN: "refused", wire.REFUSAL: Refusal.LOGIN_REFUSED.name}
    instance.replies(400, json.dumps(refused).encode())
    [link] = is_a_page(person.get("/works/made-up-1"), 403).links
    assert person.signs_in(CLIENTS, link) == "/works/made-up-1"


@DOORS
def test_the_login_service_and_the_cookie_never_show_the_address(person, door):
    page = "/warden/works/zz-marked" if door is WARDENS else "/works/zz-marked"
    started = person.get(f"{door.start}?back={page}")
    assert "zz-marked" not in started.headers["location"] + str(started.headers)


def test_the_longest_address_kept_still_fits_a_browsers_cookie(person):
    path = "/works/" + "a" * 1_990
    started = person.get(f"/sign-in?back={path}")
    assert len(started.headers["set-cookie"]) < 4_000
    assert person.signs_in(CLIENTS, f"/sign-in?back={path}") == path
