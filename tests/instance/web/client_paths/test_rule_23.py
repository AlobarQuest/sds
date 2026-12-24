"""Rule 23, the client's paths' part: neither Change Manager's credential nor the client's login
token appears in any response, log line, or alert, whatever the answer.

Both are made when the tests run. Each case below sends them, or puts one where it doesn't belong,
and everything written while it ran is searched for both.
"""

import logging

import pytest

from tests.instance.web.client_paths.conftest import CantCheck


class RaisesWithTheSecrets:
    """A record whose every call raises an error whose message holds both secrets."""

    def __init__(self, *held):
        self.message = " ".join(held)

    def entries(self, work):
        raise ConnectionError(self.message)

    def add(self, entry):
        raise ConnectionError(self.message)


def everything_written(response, hub, capsys, caplog):
    captured = capsys.readouterr()
    return "\n".join(
        [
            response.text,
            str(response.headers),
            repr(hub.sent),
            captured.out,
            captured.err,
            caplog.text,
        ]
    )


@pytest.fixture
def secrets_held(credential_text, token):
    return [credential_text, token.reveal()]


@pytest.fixture
def cases(post, headers, answer_body, request_body, application_with, secrets_held, token):
    """Each case sends both secrets and gives back the response."""
    raising = RaisesWithTheSecrets(*secrets_held)
    sent = headers()
    return {
        "an answer stored": lambda: post("/answers", answer_body()),
        "a request stored": lambda: post("/requests", request_body()),
        "a cancel stored": lambda: post("/cancels", {"work": answer_body()["work"]}),
        "a token as a cancel's work": lambda: post("/cancels", {"work": token.reveal()}),
        "a token in the text": lambda: post("/requests", request_body(text=token.reveal())),
        "a credential in the reason": lambda: post("/answers", answer_body(reason=secrets_held[0])),
        "a credential as the name": lambda: post("/requests", request_body(name=secrets_held[0])),
        "a wrong credential": lambda: post(
            "/answers", content=b"{}", sent_headers=headers(credential=token.reveal())
        ),
        "the credential as the token": lambda: post(
            "/requests",
            request_body(),
            sent_headers=headers(authorization=f"Bearer {secrets_held[0]}"),
        ),
        "a non-bearer token": lambda: post(
            "/answers", answer_body(), sent_headers=headers(authorization=token.reveal())
        ),
        "couldn't check the token": lambda: application_with(checker=CantCheck()).post(
            "/answers", json=answer_body(), headers=sent
        ),
        "a record that raises": lambda: application_with(record=raising).post(
            "/answers", json=answer_body(), headers=sent
        ),
        "a request's record that raises": lambda: application_with(record=raising).post(
            "/requests", json=request_body(), headers=sent
        ),
        "members that raise": lambda: application_with(members=lambda: raising.entries("any")).post(
            "/requests", json=request_body(), headers=sent
        ),
    }


CASES = [
    "an answer stored",
    "a request stored",
    "a cancel stored",
    "a token as a cancel's work",
    "a token in the text",
    "a credential in the reason",
    "a credential as the name",
    "a wrong credential",
    "the credential as the token",
    "a non-bearer token",
    "couldn't check the token",
    "a record that raises",
    "a request's record that raises",
    "members that raise",
]


@pytest.mark.parametrize("case", CASES)
def test_rule_23_neither_secret_reaches_a_response_log_line_or_alert(
    cases, at_decide, hub, capsys, caplog, secrets_held, case
):
    caplog.set_level(logging.DEBUG)
    response = cases[case]()
    written = everything_written(response, hub, capsys, caplog)
    for held in secrets_held:
        assert held not in written
    assert "Traceback" not in written


@pytest.mark.parametrize("path", ["/answers", "/requests", "/cancels"])
def test_rule_23_a_server_errors_alert_holds_neither_secret(
    application_with, answer_body, request_body, headers, hub, capsys, caplog, secrets_held, path
):
    caplog.set_level(logging.DEBUG)

    def clock():
        raise RuntimeError(" ".join(secrets_held))

    bodies = {"/answers": answer_body(), "/requests": request_body(), "/cancels": {"work": "a"}}
    body = bodies[path]
    response = application_with(clock=clock).post(path, json=body, headers=headers())
    assert response.status_code == 500
    [sent] = hub.sent
    assert "RuntimeError" in sent["title"]
    written = everything_written(response, hub, capsys, caplog)
    for held in secrets_held:
        assert held not in written
