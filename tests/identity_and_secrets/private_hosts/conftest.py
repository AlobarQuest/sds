"""The outbound guard with one private host set, over a made-up sender that keeps each URL."""

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.private_hosts import Private, PrivateHost

INSTANCE = PrivateHost(Private.INSTANCE, "client-a-instance")
LANDLORD = PrivateHost(Private.LANDLORD, "landlord-a1")


class KeepsUrls:
    def __init__(self):
        self.reply = Reply(200, b"{}")
        self.urls = []

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        self.urls.append(url)
        return self.reply


@pytest.fixture
def network():
    return KeepsUrls()


@pytest.fixture
def send(network):
    """Sends one POST to `host` through a guard whose private host is `private`, with a permit
    that allows everything, so only the guard's own rule can refuse it."""

    def sent(private, host):
        guard = Outbound(network, sleep=lambda _: None, private=private)
        return guard.send(
            "POST",
            host,
            "/v1/ask",
            query=(),
            headers={"User-Agent": "t"},
            permit=lambda method, asked, path: True,
            credential=None,
            body=b"{}",
            timeout=1.0,
        )

    return sent
