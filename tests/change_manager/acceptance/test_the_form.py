"""The acceptance form's body: accept, or don't accept with a reason or none, each field at most
once and no other. A blank reason is none, and a reason with accept isn't an acceptance form. The
route checks the form's type and cap with the answer form's own (`test_the_route.py`)."""

import pytest

from sds.change_manager.acceptance_form import PostedAcceptance, posted_acceptance
from sds.change_manager.caller import Acceptance


@pytest.mark.parametrize(
    ("body", "given"),
    [
        (b"acceptance=accept", PostedAcceptance(Acceptance.ACCEPT, None)),
        (b"acceptance=accept&reason=", PostedAcceptance(Acceptance.ACCEPT, None)),
        (b"acceptance=accept&reason=+%0A", PostedAcceptance(Acceptance.ACCEPT, None)),
        (b"acceptance=not_accept", PostedAcceptance(Acceptance.NOT_ACCEPT, None)),
        (b"acceptance=not_accept&reason=+", PostedAcceptance(Acceptance.NOT_ACCEPT, None)),
        (
            b"reason=Not+what+we+asked%2C+%C3%A9.&acceptance=not_accept",
            PostedAcceptance(Acceptance.NOT_ACCEPT, "Not what we asked, é."),
        ),
    ],
)
def test_an_acceptance_form_gives_its_answer_and_its_reason_or_none(body, given):
    assert posted_acceptance(body) == given


@pytest.mark.parametrize(
    "body",
    [
        b"acceptance=accept&reason=it%27s+right",
        b"acceptance=accept&acceptance=accept",
        b"acceptance=not_accept&reason=a&reason=b",
        b"acceptance=accept&made_up=1",
        b"acceptance=accept&choice=approve",
        b"acceptance=ACCEPT",
        b"acceptance=approve",
        b"acceptance=",
        b"acceptance",
        b"reason=a",
        b"acceptance=\xff",
        b"acceptance=accept&reason=%FF",
        b"acceptance=accept&&reason=",
        b"",
    ],
)
def test_a_body_that_isnt_an_acceptance_form_gives_none(body):
    assert posted_acceptance(body) is None


def test_the_reason_isnt_in_the_posted_acceptances_repr():
    assert "made-up-reason" not in repr(
        posted_acceptance(b"acceptance=not_accept&reason=made-up-reason")
    )
