"""Rule 23, the read route's part: neither Change Manager's credential nor the client's login token
appears in any response, log line, or alert, whatever the answer. Nor does the text of an error that
kept an entry off the wire, nor a `CouldntRead`'s reason: either can repeat what the record holds.

Both secrets are made when the tests run. Each case sends them, or puts one where it doesn't belong,
and everything written while it ran is searched.
"""

import logging

import pytest

from sds.orchestrator.stages import Stage
from sds.record.errors import CantBeKeptError
from tests.instance.web.client_paths.conftest import ONE_WORK, CantCheck
from tests.instance.web.client_paths.test_rule_23 import RaisesWithTheSecrets, everything_written
from tests.record.reading.conftest import asked_for

COULDNT_READ_TEXT = "couldn't be read"


@pytest.fixture
def secrets_held(credential_text, token):
    return [credential_text, token.reveal()]


@pytest.fixture
def cases(read, headers, secrets_held, token):
    raising = RaisesWithTheSecrets(*secrets_held)

    class ListsWithTheSecrets(RaisesWithTheSecrets):
        def page(self, number, people, arrived_before):
            raise ConnectionError(self.message)

    return {
        "a read": lambda: read(),
        "a read of one work": lambda: read(path=ONE_WORK),
        "one work's entries that raise": lambda: read(
            path=ONE_WORK, record=ListsWithTheSecrets(*secrets_held)
        ),
        "a page that isn't one": lambda: read(path=f"/record?page={secrets_held[0]}"),
        "a work named by a secret": lambda: read(path=f"/record/work?work={secrets_held[0]}"),
        "a member named by a secret": lambda: read(
            path=f"/record/onboarding?member={secrets_held[0]}"
        ),
        "a wrong credential": lambda: read(headers(credential=token.reveal())),
        "the credential as the token": lambda: read(
            headers(authorization=f"Bearer {secrets_held[0]}")
        ),
        "a non-bearer token": lambda: read(headers(authorization=token.reveal())),
        "couldn't check the token": lambda: read(checker=CantCheck()),
        "a record that raises": lambda: read(record=ListsWithTheSecrets(*secrets_held)),
        "members that raise": lambda: read(members=lambda: raising.entries("any")),
    }


CASES = [
    "a read",
    "a read of one work",
    "one work's entries that raise",
    "a page that isn't one",
    "a work named by a secret",
    "a member named by a secret",
    "a wrong credential",
    "the credential as the token",
    "a non-bearer token",
    "couldn't check the token",
    "a record that raises",
    "members that raise",
]


@pytest.mark.parametrize("case", CASES)
def test_rule_23_neither_secret_reaches_a_response_log_line_or_alert(
    cases, make_flow, hub, capsys, caplog, secrets_held, case
):
    caplog.set_level(logging.DEBUG)
    # The test's own HTTP client logs each URL it asks for; the instance never does.
    caplog.set_level(logging.WARNING, logger="httpx")
    asked_for(make_flow("work-a"))
    response = cases[case]()
    written = everything_written(response, hub, capsys, caplog)
    for held in secrets_held:
        assert held not in written
    assert "Traceback" not in written


def test_rule_23_an_error_that_kept_an_entry_off_the_wire_is_named_by_type_only(
    read, make_flow, monkeypatch, hub, capsys, caplog, secrets_held
):
    caplog.set_level(logging.DEBUG)
    asked_for(make_flow("work-a"))
    text = f"an entry that holds {' '.join(secrets_held)}"

    def refuses(_entry):
        raise CantBeKeptError(text)

    monkeypatch.setattr("sds.instance.web.record_reply.row_of", refuses)
    response = read(path=ONE_WORK)
    assert response.status_code == 503
    written = everything_written(response, hub, capsys, caplog)
    assert "CantBeKeptError" in written
    assert text not in written
    for held in secrets_held:
        assert held not in written


def test_rule_23_a_couldnt_read_is_named_by_its_class_only(read, make_flow, hub, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    flow = make_flow("work-a")
    flow.stages[Stage.INTAKE].default_facts = False
    asked_for(flow)
    response = read(path=ONE_WORK)
    [version] = response.json()["work"]["versions"]
    assert version["refusal"] == "CouldntRead"
    assert COULDNT_READ_TEXT not in everything_written(response, hub, capsys, caplog)
