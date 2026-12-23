"""The HTTPS sender: urllib's opener with no redirect and no proxy from the environment.

A handler stands for the network inside the real opener, so urllib's own redirect and error
handling run as they would against a server.
"""

import io
import urllib.request
import urllib.response
from email.message import Message

import pytest

from sds.identity_and_secrets import https_sender
from sds.identity_and_secrets.https_sender import (
    LARGEST_BODY,
    BodyTooLarge,
    HttpsSender,
    no_redirect_opener,
)
from sds.identity_and_secrets.outbound import Reply


class FakeHttps(urllib.request.BaseHandler):
    handler_order = 400

    def __init__(self, status, body=b"{}", location=None):
        self.status = status
        self.body = body
        self.location = location
        self.sent = []
        self.bodies = []

    def https_open(self, request):
        self.sent.append((request, request.timeout))
        self.bodies.append(request.data)
        headers = Message()
        if self.location:
            headers["Location"] = self.location
        reply = urllib.response.addinfourl(
            io.BytesIO(self.body), headers, request.full_url, self.status
        )
        setattr(reply, "msg", "made up")
        return reply


def sender_over(network):
    opener = no_redirect_opener()
    opener.add_handler(network)
    return HttpsSender(opener)


def test_a_reply_is_its_status_and_body():
    network = FakeHttps(200, b'{"a": 1}')
    reply = sender_over(network)(
        "GET", "https://api.example.test/a", {"User-Agent": "t"}, None, 4.0
    )
    assert reply == Reply(200, b'{"a": 1}')
    request, timeout = network.sent[0]
    assert request.get_method() == "GET"
    assert timeout == 4.0


@pytest.mark.parametrize("status", [400, 401, 403, 404, 429, 500, 502])
def test_a_failed_status_is_a_reply_not_an_error(status):
    reply = sender_over(FakeHttps(status, b"{}"))(
        "GET", "https://api.example.test/a", {}, None, 4.0
    )
    assert reply == Reply(status, b"{}")


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_redirect_is_never_followed(status):
    network = FakeHttps(status, location="https://elsewhere.example/x")
    reply = sender_over(network)(
        "GET", "https://api.example.test/a", {"Authorization": "Bearer made-up"}, None, 4.0
    )
    assert (reply.status, reply.location) == (status, "https://elsewhere.example/x")
    assert "elsewhere" not in repr(reply)
    assert len(network.sent) == 1


def test_headers_are_never_resent_by_urllib_on_a_redirect():
    network = FakeHttps(200)
    sender_over(network)(
        "GET", "https://api.example.test/a", {"Authorization": "Bearer x"}, None, 4.0
    )
    request, _ = network.sent[0]
    assert request.unredirected_hdrs["Authorization"] == "Bearer x"
    assert "Authorization" not in request.headers


def test_no_proxy_from_the_environment_is_used(monkeypatch):
    monkeypatch.setenv("https_proxy", "http://proxy.example.test:3128")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example.test:3128")
    network = FakeHttps(200)
    sender_over(network)("GET", "https://api.example.test/a", {}, None, 4.0)
    request, _ = network.sent[0]
    assert request.host == "api.example.test"
    assert not request.has_proxy()


def test_a_body_past_the_limit_is_refused():
    network = FakeHttps(200, b"x" * (LARGEST_BODY + 1))
    with pytest.raises(BodyTooLarge):
        sender_over(network)("GET", "https://api.example.test/a", {}, None, 4.0)


def test_a_body_at_the_limit_is_read_whole():
    network = FakeHttps(200, b"x" * LARGEST_BODY)
    reply = sender_over(network)("GET", "https://api.example.test/a", {}, None, 4.0)
    assert len(reply.body) == LARGEST_BODY


def test_a_body_is_sent_as_given():
    network = FakeHttps(202)
    sender_over(network)("POST", "https://api.example.test/a", {}, b'{"a": 1}', 4.0)
    request, _ = network.sent[0]
    assert request.get_method() == "POST"
    assert network.bodies == [b'{"a": 1}']


def test_no_body_sends_none():
    network = FakeHttps(200)
    sender_over(network)("GET", "https://api.example.test/a", {}, None, 4.0)
    assert network.bodies == [None]


def test_a_body_past_a_callers_smaller_cap_is_refused():
    network = FakeHttps(200, b"x" * 11)
    with pytest.raises(BodyTooLarge):
        sender_over(network)("GET", "https://api.example.test/a", {}, None, 4.0, 10)


def test_a_body_at_a_callers_cap_is_read_whole():
    network = FakeHttps(404, b"x" * 10)
    reply = sender_over(network)("GET", "https://api.example.test/a", {}, None, 4.0, 10)
    assert reply == Reply(404, b"x" * 10)


def test_a_caller_can_ask_for_a_larger_body_than_the_senders_own_cap():
    network = FakeHttps(200, b"x" * (LARGEST_BODY + 1))
    reply = sender_over(network)(
        "GET", "https://api.example.test/a", {}, None, 4.0, LARGEST_BODY + 1
    )
    assert len(reply.body) == LARGEST_BODY + 1


def test_a_caller_cant_raise_the_cap_past_the_most_it_can_ask_for(monkeypatch):
    monkeypatch.setattr(https_sender, "LARGEST_ASKED", 10)
    network = FakeHttps(200, b"x" * 11)
    with pytest.raises(BodyTooLarge):
        sender_over(network)("GET", "https://api.example.test/a", {}, None, 4.0, 11)


@pytest.mark.parametrize("status", [200, 500])
def test_a_cap_of_none_of_the_body_gives_the_status_alone(status):
    network = FakeHttps(status, b"x" * 11)
    reply = sender_over(network)("GET", "https://api.example.test/a", {}, None, 4.0, 0)
    assert reply == Reply(status, b"")
