"""Rule 23, the Warden's read's part: neither Change Manager's credential nor the Warden's login
token appears in a reply or a log line, whatever the answer."""

import logging

import pytest

from tests.instance.web.client_paths.conftest import CantCheck


@pytest.fixture
def cases(read, headers, application_with, credential_text, wardens_token):
    return {
        "a read": lambda: read(),
        "a wrong credential": lambda: read(sent_headers=headers(credential=wardens_token.reveal())),
        "couldn't check the token": lambda: application_with(wardens_checker=CantCheck()).get(
            "/warden/record?page=1", headers=headers()
        ),
        "the credential as the token": lambda: read(
            sent_headers={
                "X-Change-Manager-Credential": credential_text,
                "Authorization": f"Bearer {credential_text}",
            }
        ),
    }


@pytest.mark.parametrize(
    "case",
    ["a read", "a wrong credential", "couldn't check the token", "the credential as the token"],
)
def test_rule_23_neither_secret_reaches_a_reply_or_a_log_line(
    cases, at_decide, capsys, caplog, credential_text, wardens_token, case
):
    caplog.set_level(logging.DEBUG)
    at_decide("work-a")
    response = cases[case]()
    captured = capsys.readouterr()
    written = "\n".join(
        [response.text, str(response.headers), captured.out, captured.err, caplog.text]
    )
    for held in (credential_text, wardens_token.reveal()):
        assert held not in written
