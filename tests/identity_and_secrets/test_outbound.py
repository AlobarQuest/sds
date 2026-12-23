"""The outbound guard: the permit is asked first, about the path that is sent, a credential goes
only into the Authorization header, and a second secret only into the header its caller names."""

import hashlib
import io
import math

import pytest

from sds.identity_and_secrets.outbound import (
    ATTEMPTS,
    PIECE,
    RETRY_WAIT,
    FileBody,
    HeaderSecret,
    NoAnswer,
    Outbound,
    Redirected,
    Refused,
    Reply,
    address,
    get_permit_for,
    without_dot_segments,
)
from sds.identity_and_secrets.values import SecretValue

HOST = "api.example.test"
HEADERS = {"User-Agent": "outbound-tests/1"}


class Sender:
    """Gives out its replies in turn; an exception in the list is raised in its turn."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.sent = []

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        self.sent.append((method, url, dict(headers), body, timeout))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def everything(method, host, path):
    return True


def send(outbound, method="GET", path="/items", **given):
    arguments = {
        "query": (),
        "headers": HEADERS,
        "permit": everything,
        "credential": None,
        "body": None,
        "timeout": 3.0,
    } | given
    return outbound.send(method, HOST, path, **arguments)


@pytest.fixture
def waits():
    return []


@pytest.fixture
def held():
    return SecretValue("made-up-value-for-outbound-tests")


@pytest.mark.parametrize(
    ("path", "resolved"),
    [
        ("/a/b", "/a/b"),
        ("/a/./b", "/a/b"),
        ("/a/../b", "/b"),
        ("/a/b/..", "/a/"),
        ("/a/b/.", "/a/b/"),
        ("/..", "/"),
        ("/../../a", "/a"),
        ("/a/b/", "/a/b/"),
        ("/compare/a...b", "/compare/a...b"),
    ],
)
def test_dot_segments_are_resolved(path, resolved):
    assert without_dot_segments(path) == resolved


def test_the_permit_sees_the_path_after_dot_segments_are_resolved(waits):
    asked = []
    sender = Sender(Reply(200, b"{}"))

    def permit(method, host, path):
        asked.append((method, host, path))
        return path.startswith("/allowed/")

    outbound = Outbound(sender, sleep=waits.append)
    with pytest.raises(Refused):
        send(outbound, path="/allowed/../other", permit=permit)
    assert asked == [("GET", HOST, "/other")]
    send(outbound, path="/allowed/./x/../y", permit=permit)
    assert sender.sent[0][1] == f"https://{HOST}/allowed/y"


@pytest.mark.parametrize(
    "path",
    [
        "items",
        "/a/%2e%2e/b",
        "/a/%2E/b",
        "/a/x%2f..%2fb",
        "/a\\..\\b",
        "/a b",
        "/a?b=c",
        "/a#b",
        "/a/\x00",
        "/a/%zz",
        "/café",
        "",
    ],
)
def test_a_path_the_permit_cant_judge_is_refused_and_sends_nothing(waits, path):
    sender = Sender()
    with pytest.raises(Refused):
        send(Outbound(sender, sleep=waits.append), path=path)
    assert sender.sent == []


@pytest.mark.parametrize("host", ["", "API.example.test", "api.example.test:443", "a..b", "a/b"])
def test_a_host_of_the_wrong_shape_is_refused(waits, host):
    sender = Sender()
    with pytest.raises(Refused):
        Outbound(sender, sleep=waits.append).send(
            "GET",
            host,
            "/items",
            query=(),
            headers=HEADERS,
            permit=everything,
            credential=None,
            body=None,
            timeout=3.0,
        )
    assert sender.sent == []


def test_the_url_is_https_with_the_query_encoded(waits):
    sender = Sender(Reply(200, b"{}"))
    send(Outbound(sender, sleep=waits.append), query=(("name", "a b&c"), ("page", "2")))
    assert sender.sent[0][1] == f"https://{HOST}/items?name=a+b%26c&page=2"


def test_the_credential_goes_only_into_the_authorization_header(waits, held):
    sender = Sender(Reply(200, b"{}"))
    send(Outbound(sender, sleep=waits.append), credential=held)
    _, url, headers, _, _ = sender.sent[0]
    assert headers["Authorization"] == f"Bearer {held.reveal()}"
    assert held.reveal() not in url
    assert headers["User-Agent"] == HEADERS["User-Agent"]


def test_an_authorization_header_given_as_text_is_refused(waits, held):
    sender = Sender()
    with pytest.raises(ValueError, match="credential"):
        send(
            Outbound(sender, sleep=waits.append),
            headers={**HEADERS, "authorization": f"Bearer {held.reveal()}"},
        )
    assert sender.sent == []


def test_a_request_names_who_sends_it(waits):
    sender = Sender()
    with pytest.raises(ValueError, match="User-Agent"):
        send(Outbound(sender, sleep=waits.append), headers={})
    assert sender.sent == []


@pytest.mark.parametrize("value", ["a\r\nX-Other: 1", "a\nb", "a\x00"])
def test_a_header_that_could_add_another_is_refused(waits, value):
    sender = Sender()
    with pytest.raises(ValueError, match="header"):
        send(Outbound(sender, sleep=waits.append), headers={**HEADERS, "Accept": value})
    assert sender.sent == []


def test_a_credential_that_could_add_a_header_is_refused_without_repeating_it(waits):
    held = SecretValue("made-up\r\nX-Other: value")
    sender = Sender()
    with pytest.raises(ValueError) as refused:
        send(Outbound(sender, sleep=waits.append), credential=held)
    assert held.reveal() not in str(refused.value)
    assert sender.sent == []


@pytest.mark.parametrize("timeout", [0, -1, math.inf, math.nan, True, "3", None])
def test_a_timeout_is_a_positive_number_of_seconds(waits, timeout):
    sender = Sender()
    with pytest.raises(ValueError, match="timeout"):
        send(Outbound(sender, sleep=waits.append), timeout=timeout)
    assert sender.sent == []


def test_the_timeout_goes_to_every_send(waits):
    sender = Sender(Reply(502, b""), Reply(200, b"{}"))
    send(Outbound(sender, sleep=waits.append), timeout=7.5)
    assert [sent[4] for sent in sender.sent] == [7.5, 7.5]


@pytest.mark.parametrize("status", [301, 302, 303, 304, 307, 308])
def test_a_redirect_is_refused_and_not_tried_again(waits, status):
    sender = Sender(Reply(status, b""))
    with pytest.raises(NoAnswer, match="redirect"):
        send(Outbound(sender, sleep=waits.append))
    assert len(sender.sent) == 1


@pytest.mark.parametrize("status", [301, 302, 303, 304, 307, 308])
def test_a_redirect_raises_redirected_holding_its_status_and_is_still_no_answer(waits, status):
    with pytest.raises(Redirected) as redirected:
        send(Outbound(Sender(Reply(status, b"made-up body")), sleep=waits.append))
    assert isinstance(redirected.value, NoAnswer)
    assert redirected.value.status == status
    assert str(redirected.value) == f"the reply was a redirect ({status}), which is never followed"


@pytest.mark.parametrize(
    ("named", "held"),
    [("https://a.example.test/x?t=made-up", "https://a.example.test/x?t=made-up"), ("", None)],
)
def test_a_redirect_holds_the_address_it_named_as_a_secret(waits, named, held):
    with pytest.raises(Redirected) as redirected:
        send(Outbound(Sender(Reply(302, b"", named)), sleep=waits.append))
    location = redirected.value.location
    assert (location.reveal() if location else None) == held
    assert "made-up" not in repr(location) + str(redirected.value)


@pytest.mark.parametrize("reply", [None, (200, b"{}"), Reply(99, b""), Reply(600, b"")])
def test_a_reply_of_the_wrong_shape_is_no_answer(waits, reply):
    with pytest.raises(NoAnswer) as failed:
        send(Outbound(Sender(reply), sleep=waits.append))
    assert type(failed.value) is NoAnswer


def test_an_address_of_the_guards_shapes_is_given_back():
    assert address(HOST, "/items/1") == (HOST, "/items/1")


@pytest.mark.parametrize(
    ("host", "path"),
    [
        ("", "/items"),
        (f"{HOST}:8443", "/items"),
        (HOST.upper(), "/items"),
        ("localhost", "/items"),
        (None, "/items"),
        (HOST, ""),
        (HOST, "items"),
        (HOST, "/items?x=1"),
        (HOST, None),
    ],
)
def test_an_address_of_another_shape_is_refused_without_repeating_it(host, path):
    with pytest.raises(ValueError) as refused:
        address(host, path)
    assert "items" not in str(refused.value)
    assert "8443" not in str(refused.value)


def test_text_of_a_str_subclass_isnt_an_address():
    class Text(str):
        pass

    with pytest.raises(ValueError):
        address(Text(HOST), "/items")
    with pytest.raises(ValueError):
        address(HOST, Text("/items"))


@pytest.mark.parametrize(
    ("method", "host", "path", "allowed"),
    [
        ("GET", HOST, "/items", True),
        ("POST", HOST, "/items", False),
        ("HEAD", HOST, "/items", False),
        ("GET", HOST, "/items/", False),
        ("GET", HOST, "/other", False),
        ("GET", "other.example.test", "/items", False),
    ],
)
def test_a_get_permit_allows_a_get_on_its_host_and_path_alone(method, host, path, allowed):
    assert get_permit_for(HOST, "/items")(method, host, path) is allowed


def test_a_sender_error_gives_only_its_type(waits, held):
    error = OSError(f"reset while sending {held.reveal()}")
    with pytest.raises(NoAnswer) as failed:
        send(Outbound(Sender(error, error, error), sleep=waits.append), credential=held)
    assert str(failed.value) == "the request got no answer: OSError"
    assert failed.value.__cause__ is None
    assert failed.value.__suppress_context__ is True


@pytest.mark.parametrize("status", [502, 503, 504])
def test_a_get_is_tried_again_on_a_gateway_error(waits, status):
    sender = Sender(Reply(status, b""), Reply(200, b"{}"))
    assert send(Outbound(sender, sleep=waits.append)) == Reply(200, b"{}")
    assert waits == [RETRY_WAIT]


def test_a_get_is_tried_again_when_it_gets_no_answer(waits):
    sender = Sender(TimeoutError(), Reply(200, b"{}"))
    assert send(Outbound(sender, sleep=waits.append)) == Reply(200, b"{}")
    assert waits == [RETRY_WAIT]


def test_a_gateway_error_that_lasts_gives_the_last_reply(waits):
    sender = Sender(*[Reply(503, b"")] * (ATTEMPTS - 1), Reply(504, b""), Reply(200, b"{}"))
    assert send(Outbound(sender, sleep=waits.append)) == Reply(504, b"")
    assert len(sender.sent) == ATTEMPTS
    assert len(waits) == ATTEMPTS - 1


def test_no_answer_that_lasts_raises_after_the_last_attempt(waits):
    sender = Sender(*[ConnectionResetError()] * ATTEMPTS, Reply(200, b"{}"))
    with pytest.raises(NoAnswer, match="ConnectionResetError"):
        send(Outbound(sender, sleep=waits.append))
    assert len(sender.sent) == ATTEMPTS


@pytest.mark.parametrize("status", [500, 403, 404, 429])
def test_any_other_failure_is_given_after_one_request(waits, status):
    sender = Sender(Reply(status, b""), Reply(200, b"{}"))
    assert send(Outbound(sender, sleep=waits.append)) == Reply(status, b"")
    assert waits == []


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_only_a_get_is_ever_tried_again(waits, method):
    gateway = Sender(Reply(502, b""), Reply(200, b"{}"))
    assert send(Outbound(gateway, sleep=waits.append), method=method) == Reply(502, b"")
    silent = Sender(TimeoutError(), Reply(200, b"{}"))
    with pytest.raises(NoAnswer):
        send(Outbound(silent, sleep=waits.append), method=method)
    assert len(gateway.sent) == len(silent.sent) == 1
    assert waits == []


@pytest.mark.parametrize("method", ["get", "", "GET ", "G\nET"])
def test_a_method_of_the_wrong_shape_is_refused(waits, method):
    sender = Sender()
    with pytest.raises(Refused):
        send(Outbound(sender, sleep=waits.append), method=method)
    assert sender.sent == []


def test_a_refusal_never_repeats_the_credential(waits, held):
    with pytest.raises(Refused) as refused:
        send(
            Outbound(Sender(), sleep=waits.append),
            path=f"/a/{held.reveal()}/../..",
            credential=held,
            permit=lambda method, host, path: False,
        )
    assert held.reveal() not in str(refused.value)


@pytest.mark.parametrize("name", ["Host", "host", "HOST"])
def test_a_host_header_is_refused_since_the_permit_judged_the_urls_host(waits, name):
    sender = Sender()
    with pytest.raises(ValueError, match="host"):
        send(Outbound(sender, sleep=waits.append), headers={**HEADERS, name: "elsewhere.example"})
    assert sender.sent == []


def test_an_error_that_isnt_the_networks_is_not_tried_again(waits):
    sender = Sender(ValueError("a body too large"), Reply(200, b"{}"))
    with pytest.raises(NoAnswer, match="ValueError"):
        send(Outbound(sender, sleep=waits.append))
    assert len(sender.sent) == 1
    assert waits == []


def test_the_body_goes_to_the_sender_as_given(waits):
    sender = Sender(Reply(202, b"{}"))
    send(Outbound(sender, sleep=waits.append), method="POST", body=b'{"a": 1}')
    assert sender.sent[0][3] == b'{"a": 1}'


def test_no_body_is_sent_as_none(waits):
    sender = Sender(Reply(200, b"{}"))
    send(Outbound(sender, sleep=waits.append))
    assert sender.sent[0][3] is None


@pytest.mark.parametrize("body", ["text", bytearray(b"{}"), 7])
def test_a_body_is_bytes_or_none(waits, body):
    sender = Sender()
    with pytest.raises(ValueError, match="body"):
        send(Outbound(sender, sleep=waits.append), method="POST", body=body)
    assert sender.sent == []


def test_a_body_that_holds_the_credential_is_refused_without_repeating_it(waits, held):
    sender = Sender()
    body = f'{{"note": "{held.reveal()}"}}'.encode()
    with pytest.raises(Refused) as refused:
        send(Outbound(sender, sleep=waits.append), method="POST", body=body, credential=held)
    assert held.reveal() not in str(refused.value)
    assert sender.sent == []


def test_a_post_with_a_body_is_never_tried_again(waits, held):
    sender = Sender(Reply(503, b""), Reply(202, b"{}"))
    reply = send(Outbound(sender, sleep=waits.append), method="POST", body=b"{}", credential=held)
    assert reply == Reply(503, b"")
    assert len(sender.sent) == 1
    assert waits == []


CREDENTIAL_HEADER = "X-Made-Up-Credential"
EXPECTED = {"User-Agent": HEADERS["User-Agent"]}


def given_as(name, value):
    return HeaderSecret(name=name, value=value)


@pytest.mark.parametrize("first", [False, True])
@pytest.mark.parametrize("second", [False, True])
def test_each_secret_goes_only_into_its_own_header_with_or_without_the_other(
    waits, held, other_held, first, second
):
    sender = Sender(Reply(200, b"{}"))
    given = {"credential": held} if first else {}
    if second:
        given["header_secret"] = given_as(CREDENTIAL_HEADER, other_held)
    send(Outbound(sender, sleep=waits.append), query=(("page", "2"), ("x", "y")), **given)
    expected = dict(EXPECTED)
    if first:
        expected["Authorization"] = f"Bearer {held.reveal()}"
    if second:
        expected[CREDENTIAL_HEADER] = other_held.reveal()
    assert sender.sent == [("GET", f"https://{HOST}/items?page=2&x=y", expected, None, 3.0)]


@pytest.mark.parametrize("name", ["Authorization", "authorization", "HOST", "host", "user-agent"])
def test_a_second_secret_under_a_name_the_guard_owns_is_refused(waits, other_held, name):
    sender = Sender()
    with pytest.raises(ValueError, match=name) as refused:
        send(Outbound(sender, sleep=waits.append), header_secret=given_as(name, other_held))
    assert other_held.reveal() not in str(refused.value)
    assert sender.sent == []


CLASHES = [CREDENTIAL_HEADER.lower(), CREDENTIAL_HEADER.upper(), CREDENTIAL_HEADER]


@pytest.mark.parametrize("name", CLASHES)
def test_a_second_secret_whose_name_headers_also_hold_is_refused(waits, other_held, name):
    sender = Sender()
    with pytest.raises(ValueError, match=CREDENTIAL_HEADER):
        send(
            Outbound(sender, sleep=waits.append),
            headers={**HEADERS, name: "text"},
            header_secret=given_as(CREDENTIAL_HEADER, other_held),
        )
    assert sender.sent == []


@pytest.mark.parametrize("name", ["", "X Credential", "X-Credential\r\nX-Other", "X:Y", 7, None])
def test_a_second_secret_under_a_name_of_the_wrong_shape_is_refused(waits, other_held, name):
    sender = Sender()
    with pytest.raises(ValueError, match="header"):
        send(Outbound(sender, sleep=waits.append), header_secret=given_as(name, other_held))
    assert sender.sent == []


@pytest.mark.parametrize("value", ["made-up-text", b"made-up-bytes", None])
def test_a_second_secret_that_isnt_a_secrets_value_is_refused(waits, value):
    sender = Sender()
    with pytest.raises(ValueError, match="secret's value"):
        send(Outbound(sender, sleep=waits.append), header_secret=given_as(CREDENTIAL_HEADER, value))
    assert sender.sent == []


@pytest.mark.parametrize("given", ["made-up-text", ("X-A", "made-up-text"), 7])
def test_a_second_secret_of_the_wrong_kind_is_refused(waits, given):
    sender = Sender()
    with pytest.raises(ValueError, match="header"):
        send(Outbound(sender, sleep=waits.append), header_secret=given)
    assert sender.sent == []


def test_a_get_with_a_second_secret_is_tried_again(waits, held, other_held):
    sender = Sender(Reply(503, b""), TimeoutError(), Reply(200, b"{}"))
    reply = send(
        Outbound(sender, sleep=waits.append),
        credential=held,
        header_secret=given_as(CREDENTIAL_HEADER, other_held),
    )
    assert reply == Reply(200, b"{}")
    assert len(sender.sent) == ATTEMPTS
    assert waits == [RETRY_WAIT] * (ATTEMPTS - 1)
    assert all(sent[2][CREDENTIAL_HEADER] == other_held.reveal() for sent in sender.sent)


def test_a_post_with_a_second_secret_is_sent_once(waits, other_held):
    sender = Sender(Reply(503, b""), Reply(202, b"{}"))
    reply = send(
        Outbound(sender, sleep=waits.append),
        method="POST",
        body=b"{}",
        header_secret=given_as(CREDENTIAL_HEADER, other_held),
    )
    assert reply == Reply(503, b"")
    assert len(sender.sent) == 1
    assert waits == []


ITS_OWN = 7


class CappedSender:
    """Keeps the cap it's given for each request, or its own when it's given none."""

    def __init__(self):
        self.caps = []

    def __call__(self, method, url, headers, body, timeout, largest_body=ITS_OWN):
        self.caps.append(largest_body)
        return Reply(200, b"")


def test_a_callers_cap_on_the_replys_body_reaches_the_sender():
    sender = CappedSender()
    outbound = Outbound(sender, sleep=lambda _: None)
    send(outbound, largest_body=1024)
    send(outbound, largest_body=0)
    send(outbound)
    assert sender.caps == [1024, 0, ITS_OWN]


@pytest.mark.parametrize("cap", [-1, 1.5, True, "1024"])
def test_a_cap_that_isnt_a_number_of_bytes_is_refused_and_nothing_is_sent(cap):
    sender = CappedSender()
    with pytest.raises(ValueError):
        send(Outbound(sender, sleep=lambda _: None), largest_body=cap)
    assert sender.caps == []


def a_file(content, before=b""):
    return FileBody(io.BytesIO(before + content + b"after"), len(content), start=len(before))


def test_a_files_body_is_its_part_of_the_file_in_pieces_and_again_when_read_again():
    content = b"a" * PIECE + b"b" * 7
    body = a_file(content, before=b"a line\n")
    for _ in range(2):
        assert [len(piece) for piece in body.pieces()] == [PIECE, 7]
        assert b"".join(body.pieces()) == content
    assert body.sha256() == hashlib.sha256(content).digest()


def test_a_files_body_goes_to_the_sender_unread(waits):
    sender = Sender(Reply(200, b""))
    body = a_file(b"made-up dump")
    send(Outbound(sender, sleep=waits.append), "PUT", body=body)
    assert sender.sent[0][3] is body


@pytest.mark.parametrize("before", [0, 1, 15, 31, 32])
@pytest.mark.parametrize("which", ["credential", "header_secret"])
def test_a_files_body_that_holds_a_secret_is_refused_wherever_the_pieces_meet(
    waits, held, which, before
):
    """`before` is how much of the secret is in the first piece; the rest is in the second."""
    sender = Sender()
    value = held.reveal().encode()
    content = b"x" * (PIECE - before) + value + b"y" * 9
    secret = held if which == "credential" else HeaderSecret("X-Second", held)
    with pytest.raises(Refused) as refused:
        send(
            Outbound(sender, sleep=waits.append),
            "PUT",
            **{"body": a_file(content), which: secret},
        )
    assert held.reveal() not in str(refused.value)
    assert sender.sent == []


def test_a_files_body_that_nearly_holds_a_secret_is_sent(waits, held):
    sender = Sender(Reply(200, b""))
    value = held.reveal().encode()
    content = b"x" * (PIECE - 5) + value[:5] + b"-" + value[5:]
    send(Outbound(sender, sleep=waits.append), "PUT", body=a_file(content), credential=held)
    assert len(sender.sent) == 1


def test_a_files_body_that_ends_early_is_refused_and_nothing_is_sent(waits):
    sender = Sender()
    with pytest.raises(Refused, match="OSError"):
        send(Outbound(sender, sleep=waits.append), "PUT", body=FileBody(io.BytesIO(b"short"), 9))
    assert sender.sent == []
