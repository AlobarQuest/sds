"""Rule 31: an approval is tied to the proven identity of whoever gave it and to the fingerprint of
the exact thing approved. The client's approval of an onboarding names the person the login check
names and the fingerprint of the onboarding proposed last; an answer naming any other fingerprint
is refused, and nothing is recorded."""

from dataclasses import replace

from sds.orchestrator.entries import Answer
from tests.decide.conftest import WHO_ANSWERED


def test_rule_31_the_approval_names_the_client_and_the_fingerprint_approved(
    post, onboarding_body, answers, proposed
):
    response = post("/answers", onboarding_body())
    assert (response.status_code, response.json()) == (200, {"taken": "stored"})
    [approval] = answers()
    assert (approval.by, approval.fingerprint, approval.answer) == (
        WHO_ANSWERED,
        proposed.fingerprint,
        Answer.APPROVE,
    )


def test_rule_31_an_answer_naming_a_stale_fingerprint_is_refused_and_records_nothing(
    post, onboarding_body, answers, member_record, proposed
):
    member_record.add(replace(proposed, missing=()))
    response = post("/answers", onboarding_body())
    assert (response.status_code, response.json()) == (
        400,
        {"taken": "refused", "refusal": "NOT_THE_ONBOARDING"},
    )
    assert answers() == []
