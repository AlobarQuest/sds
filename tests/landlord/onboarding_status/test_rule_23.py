"""Rule 23 for the status of an onboarding: no line it prints holds a secret or a secret's ID."""

import pytest

from sds.identity_and_secrets.uuids import UUID_HEX
from tests.landlord.server_kit.conftest import SECRETS


@pytest.mark.parametrize("number", [1, 2, 9])
def test_rule_23_the_status_prints_no_secret_and_no_secrets_id(onboarding, number):
    onboarding.stopped_at(number)
    onboarding.run()
    assert onboarding.stands
    assert [value for value in SECRETS.values() if value in onboarding.said] == []
    assert UUID_HEX.search(onboarding.said) is None
