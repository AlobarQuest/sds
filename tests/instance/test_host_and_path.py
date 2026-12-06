"""The host and path of an https address a setting allows: the one split `HttpsAddress.allows` and
Change Manager's sign-in addresses both use.

The allowed cases are `HttpsAddress`'s own, read from its rule 32 tests, as TOML reads them.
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


@pytest.mark.parametrize("value", ACCEPTED)
def test_an_allowed_address_gives_the_host_and_path_a_reader_gives(value):
    assert ADDRESS.allows(value) is True
    parts = urlsplit(value)
    assert host_and_path(value) == (parts.netloc, parts.path)


@pytest.mark.parametrize(
    ("value", "host"),
    [
        ("https:///a/", ""),
        ("https://", ""),
        ("https://someone@login.example.test/a/", "someone@login.example.test"),
        ("https://@login.example.test/a/", "@login.example.test"),
        ("https://login.example.test:8443/a/", "login.example.test:8443"),
        ("https://login.example.test:/a/", "login.example.test:"),
    ],
)
def test_the_host_allows_refuses_is_the_one_the_helper_gives(value, host):
    # `allows` refuses an empty host, or one holding a user or a port, as the helper gives it.
    assert host_and_path(value)[0] == host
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
