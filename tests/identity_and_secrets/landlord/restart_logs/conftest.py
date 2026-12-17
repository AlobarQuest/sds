"""The restart's and the logs' callers, over the stand-in landlord, which answers each with the
reply a test gives it. Nothing here is real."""

import pytest

from sds.identity_and_secrets.landlord_logs import LogsCaller
from sds.identity_and_secrets.landlord_replies import Asker
from sds.identity_and_secrets.landlord_restart import RestartCaller
from tests.identity_and_secrets.landlord.conftest import HOST, TIMEOUT

APP = "client-a-app"
ASK_ID = "0b6f2c1e-made-up-ask"


@pytest.fixture
def asker(placed, landlord_outbound):
    return Asker(HOST, placed, landlord_outbound, timeout=TIMEOUT)


@pytest.fixture
def restarts(asker):
    return RestartCaller(asker)


@pytest.fixture
def logs(asker):
    return LogsCaller(asker)
