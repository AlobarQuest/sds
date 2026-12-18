"""The client's answer to an onboarding proposed, on `POST /answers`, and the read that shows it
(D-174). The member's record is in memory, holding one onboarding proposed for the client's member;
the record of work is in memory and holds nothing. Every name and value here is made up.
"""

import pytest

from sds.record.member_entries import MemberName
from sds.record.onboarding_entries import OnboardingAnswered
from sds.record.onboardings import Onboardings
from sds.record.samples import onboarding_proposed
from tests.orchestrator.conftest import InMemoryRecord
from tests.record.conftest import InMemoryMemberRecord

CLIENT = "client-made-up"
MEMBER = MemberName(client=CLIENT, name="member-1")


@pytest.fixture
def record():
    return InMemoryRecord()


@pytest.fixture
def proposed():
    return onboarding_proposed(MEMBER)


@pytest.fixture
def member_record(proposed):
    member_record = InMemoryMemberRecord()
    member_record.add(proposed)
    return member_record


@pytest.fixture
def onboardings(member_record):
    return Onboardings(CLIENT, member_record, member_record)


@pytest.fixture
def onboarding_body(proposed):
    """An approval of the onboarding proposed, with any field changed."""
    body = {"member": MEMBER.name, "fingerprint": str(proposed.fingerprint), "answer": "approve"}
    return lambda **changes: body | changes


@pytest.fixture
def answers(member_record):
    """The answers the member's record holds."""
    return lambda: [entry for entry in member_record.kept if type(entry) is OnboardingAnswered]
