"""Rule 26, the login token's part: the checker has only the access its job needs.

One GET, to the one keys address, with no credential, for each fetch of the keys, which are kept for
5 minutes (`published_keys/test_published_keys.py`); its permit allows nothing else.
"""

import pytest

from tests.identity_and_secrets.conftest import KEYS_ADDRESS, KEYS_PATH, LOGIN_HOST


def test_rule_26_a_check_makes_one_get_to_the_keys_address(checker, login_service, keys_sender):
    checker.check(login_service.token())
    assert [(method, url) for method, url, _headers, _body in keys_sender.sent] == [
        ("GET", KEYS_ADDRESS)
    ]


def test_rule_26_a_second_check_asks_for_nothing_more(checker, login_service, keys_sender):
    checker.check(login_service.token())
    checker.check(login_service.token())
    assert len(keys_sender.sent) == 1


def test_rule_26_the_permit_allows_only_a_get_of_the_keys_address(checker, login_service, outbound):
    checker.check(login_service.token())
    [permit] = outbound.permits
    assert permit("GET", LOGIN_HOST, KEYS_PATH) is True


@pytest.mark.parametrize(
    ("method", "host", "path"),
    [
        ("POST", LOGIN_HOST, KEYS_PATH),
        ("PUT", LOGIN_HOST, KEYS_PATH),
        ("GET", "another.example.test", KEYS_PATH),
        ("GET", LOGIN_HOST, "/application/o/made-up-change-manager/"),
        ("GET", LOGIN_HOST, f"{KEYS_PATH}more/"),
        ("GET", LOGIN_HOST, "/"),
    ],
)
def test_rule_26_the_permit_refuses_anything_else(
    checker, login_service, outbound, method, host, path
):
    checker.check(login_service.token())
    [permit] = outbound.permits
    assert permit(method, host, path) is False


def test_rule_26_the_keys_are_fetched_with_no_credential(checker, login_service, outbound):
    checker.check(login_service.token())
    assert outbound.credentials == [None]
