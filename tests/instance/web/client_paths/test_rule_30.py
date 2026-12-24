"""Rule 30, the client's paths' part: what arrives from outside is checked before it's used.

The credential is checked before anything else, the token before the body's fields, and each field
by the path. A field the path doesn't take is refused, never dropped. The time is the instance's,
never one that arrives, and the member is the one the client's portfolio holds.
"""

import pytest

from sds.orchestrator.entries import Answered


@pytest.mark.parametrize("path", ["/answers", "/requests", "/cancels"])
def test_rule_30_a_refused_token_is_refused_before_a_malformed_body(post, headers, path):
    response = post(path, content=b"\xff not json", sent_headers=headers(authorization="Bearer x"))
    assert response.json() == {"taken": "refused", "refusal": "LOGIN_REFUSED"}


def test_rule_30_a_time_that_arrives_is_refused_and_the_instances_is_used(
    post, answer_body, at_decide, record
):
    refused = post("/answers", answer_body(at="2020-01-01T00:00:00+00:00"))
    assert refused.json() == {"taken": "refused", "refusal": "NOT_AN_ANSWER"}
    assert post("/answers", answer_body()).json() == {"taken": "stored"}
    [entry] = [entry for entry in record.entries(at_decide.work) if type(entry) is Answered]
    assert entry.at == at_decide.now


def test_rule_30_the_member_is_the_portfolios_and_its_client_is_never_one_that_arrives(
    post, request_body, record, portfolio
):
    assert post("/requests", request_body(client="another-client")).json()["taken"] == "refused"
    body = request_body()
    assert post("/requests", body).json() == {"taken": "stored"}
    [entry] = record.entries(body["name"])
    assert entry.client == portfolio.client.name


@pytest.mark.parametrize(
    "number", [1.0, "1", True, None, 2**63, -1], ids=["float", "text", "bool", "null", "big", "neg"]
)
def test_rule_30_a_number_that_isnt_a_whole_version_number_is_refused(
    post, answer_body, at_decide, number
):
    response = post("/answers", answer_body(number=number))
    assert response.json() == {"taken": "refused", "refusal": "NOT_AN_ANSWER"}
