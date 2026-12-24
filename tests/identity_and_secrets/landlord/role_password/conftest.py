"""The role password caller, over the landlord's stand-in, which answers what a test gives it."""

import pytest

from sds.identity_and_secrets.landlord_replies import Asker
from sds.identity_and_secrets.landlord_role_password import RolePasswordCaller
from sds.identity_and_secrets.scram import verifier_for
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import HOST, TIMEOUT

RECORD = "client-a-record"
PASSWORD = SecretValue("a-made-up-password")
VERIFIER = verifier_for(PASSWORD)


@pytest.fixture
def passwords(placed, landlord_outbound):
    return RolePasswordCaller(Asker(HOST, placed, landlord_outbound, timeout=TIMEOUT))
