"""Rule 31, the client's paths' part: a stored answer is tied to the proven identity of whoever gave
it, the login the real login token checker names, and to the fingerprint of the stored version.

The real checker and its made-up login service are `tests/identity_and_secrets/conftest.py`'s.
"""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Answered, Proposed
from sds.propose.proposal_version import fingerprint
from tests.identity_and_secrets.conftest import (
    LOGIN,
    checker,
    keys_sender,
    login_service,
    outbound,
)

__all__ = ["checker", "keys_sender", "login_service", "outbound"]


@pytest.fixture
def token(login_service):
    return login_service.token()


def test_rule_31_the_stored_answer_names_the_tokens_person_and_the_stored_versions_fingerprint(
    post, answer_body, at_decide, record
):
    assert post("/answers", answer_body()).json() == {"taken": "stored"}
    entries = record.entries(at_decide.work)
    [proposed] = [entry for entry in entries if type(entry) is Proposed]
    [answered] = [entry for entry in entries if type(entry) is Answered]
    assert answered.by == Actor(ActorKind.PERSON_AT_THE_CLIENT, LOGIN)
    assert answered.fingerprint == fingerprint(proposed.version)


def test_rule_31_an_answer_to_another_fingerprint_isnt_stored(post, answer_body, at_decide, record):
    response = post("/answers", answer_body(fingerprint="sha256:" + "a" * 64))
    assert response.json() == {"taken": "refused", "refusal": "NOT_THE_VERSION"}
    assert [entry for entry in record.entries(at_decide.work) if type(entry) is Answered] == []
