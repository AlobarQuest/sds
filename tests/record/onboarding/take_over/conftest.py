"""Onboardings proposed that take over an app that already runs, as the record reads them. No code
writes one yet, so each is made from a body (`sds.record.last_release.READ_AHEAD`)."""

import json

import pytest

from sds.orchestrator.entries import Answer
from sds.record.last_release import entry_ahead
from sds.record.onboarding_entries import OnboardingAnswered
from sds.record.samples import CLIENT, NOON, take_overs_proposed

WHOLE, UNCHECKED = take_overs_proposed()


@pytest.fixture
def body():
    """The body whose takeover was read whole, to change freely."""
    return json.loads(json.dumps(WHOLE))


def proposed_of(body):
    return entry_ahead("OnboardingProposed", body)


def approval(proposed):
    return OnboardingAnswered(
        member=proposed.member,
        by=CLIENT,
        at=NOON,
        fingerprint=proposed.fingerprint,
        answer=Answer.APPROVE,
    )
