"""The host and path of an https address a setting allows: the one split `HttpsAddress.allows` and
Change Manager's sign-in addresses both use.

The cases are `HttpsAddress`'s own, read from its rule 32 tests, as TOML reads them.
"""

import tomllib
from urllib.parse import urlsplit

import pytest

from sds.instance.kinds import HttpsAddress, host_and_path
from tests.instance import test_rule_32

ADDRESS = HttpsAddress(name="service", meaning="Where the service is.")


def cases_of(test):
    """A rule 32 test's addresses, as a configuration file holding each would give it."""
    (mark,) = test.pytestmark
    return [tomllib.loads(f'service = "{value}"')["service"] for value in mark.args[1]]


ACCEPTED = cases_of(test_rule_32.test_rule_32_an_https_address_of_the_allowed_form_is_accepted)
REFUSED = cases_of(test_rule_32.test_rule_32_an_address_outside_the_allowed_form_refuses)


@pytest.mark.parametrize("value", ACCEPTED)
def test_an_allowed_address_gives_the_host_and_path_a_reader_gives(value):
    assert ADDRESS.allows(value) is True
    parts = urlsplit(value)
    assert host_and_path(value) == (parts.netloc, parts.path)


@pytest.mark.parametrize("value", REFUSED)
def test_allows_judges_the_same_addresses_with_the_helper_in_place(value):
    assert ADDRESS.allows(value) is False


@pytest.mark.parametrize(
    ("value", "host", "path"),
    [
        ("https://login.example.test", "login.example.test", ""),
        ("https://login.example.test/", "login.example.test", "/"),
        ("https://login.example.test/a/b/", "login.example.test", "/a/b/"),
    ],
)
def test_the_path_starts_at_the_first_slash_after_the_host(value, host, path):
    assert host_and_path(value) == (host, path)
