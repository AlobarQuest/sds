"""Rule 30, the address a sign-in returns to: only a path of one of the same way in's own pages is
kept, and it's checked again when the person comes back. Anything else is the home page."""

from urllib.parse import quote

import pytest

from sds.change_manager.sign_in_routes import STATE_COOKIE
from tests.change_manager.signing_in.conftest import CLIENTS, DOORS, WARDENS

ELSEWHERE = [
    "https://elsewhere.example.test/",
    "//elsewhere.example.test/works/a",
    "/\\elsewhere.example.test",
    "\\\\elsewhere.example.test",
    "/works/../sign-out",
    "/works/..",
    "/works/%2e%2e",
    "/works/",
    "/works/a/b",
    "/works/a?then=https://elsewhere.example.test",
    "/works/a#b",
    "/works/a\r\nSet-Cookie: b=c",
    "/works/%0",
    "/works/%FF",
    "/works/é",
    "/works/%c3%a9",
    "/works/" + "a" * 5_000,
    "/sign-out",
    "/sign-in",
    "/signed-in/",
    "/directives/change",
    "/exposures/rotated",
    "/health/live",
    "/version",
    "/nothing-here",
    " /directives",
    "",
]


@pytest.mark.parametrize("given", ELSEWHERE)
@DOORS
def test_rule_30_an_address_that_isnt_its_own_page_is_the_home_page(person, door, given):
    link = f"{door.start}?back={quote(given, safe='')}"
    assert person.signs_in(door, link) == door.home


def test_rule_30_an_address_given_twice_is_the_home_page(person):
    assert person.signs_in(CLIENTS, "/sign-in?back=/directives&back=/directives") == "/"


@pytest.mark.parametrize(
    ("door", "others"),
    [(CLIENTS, "/warden/directives"), (WARDENS, "/directives"), (WARDENS, "/works/a")],
)
def test_rule_30_one_way_in_never_returns_to_the_others_pages(person, door, others):
    assert person.signs_in(door, f"{door.start}?back={others}") == door.home


def test_rule_30_the_address_is_checked_again_on_the_way_back(person, pending):
    # A sealed sign-in that holds an address the start would never seal.
    begun = pending.begin("https://elsewhere.example.test/")
    person.cookies[STATE_COOKIE] = pending.seal(begun)
    claims = person.login_service.claims(nonce=begun.nonce)
    person.made_up.gives_token(person.login_service.token(claims))
    response = person.get(CLIENTS.callback, params={"state": begun.state, "code": "c"})
    assert (response.status_code, response.headers["location"]) == (303, "/")
