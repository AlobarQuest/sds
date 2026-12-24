"""An onboarding's page through the real instance: the client's Change Manager, signed in."""

import time
from urllib.parse import urlencode

import pytest

from sds.change_manager.answer_form import CHOICE, FINGERPRINT, REASON
from sds.change_manager.application import change_manager_application
from sds.change_manager.sign_in_parts import ONBOARDING_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE
from sds.instance.web import wire
from sds.record.member_entries import MemberName
from sds.record.onboarding_entries import OnboardingAnswered
from tests.change_manager.conftest import BUILD, CHANGE_MANAGER_BASE, client_of
from tests.record.reading.conftest import PORTFOLIO

MEMBER = MemberName(client=PORTFOLIO.client.name, name="member-1")
PAGE = f"{ONBOARDING_PATH}/{MEMBER.name}"
FORM = "application/x-www-form-urlencoded"


@pytest.fixture
def client(parts, pending, sessions, real_caller, wardens):
    return client_of(
        change_manager_application(
            BUILD,
            sign_in_parts=parts,
            pending=pending,
            sessions=sessions,
            caller=real_caller,
            wardens=wardens,
        )
    )


@pytest.fixture
def cookie(sessions, token):
    session = sessions.begin(token, int(time.time()) + 600)
    return {"Cookie": f"{SESSION_COOKIE}={session}"}


@pytest.fixture
def at_decide_once(at_decide):
    """The real instance's clock is its record's last entry's, so the record holds one work."""
    at_decide("work-made-up-1")


def posted(client, cookie, fingerprint, choice=wire.APPROVE):
    body = urlencode({FINGERPRINT: fingerprint, CHOICE: choice, REASON: ""}).encode()
    headers = {**cookie, "Origin": CHANGE_MANAGER_BASE, "Content-Type": FORM}
    return client.post(f"{PAGE}/answer", content=body, headers=headers)


def answers(member_record):
    return [entry for entry in member_record.kept if type(entry) is OnboardingAnswered]
