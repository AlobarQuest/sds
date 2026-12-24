"""Rule 11: the record says who did what. The report's entry names the Warden who made it."""

import pytest

from sds.identity_and_secrets.inventory import LANDLORD_CREDENTIAL, RECORD_PASSWORD
from tests.instance.report_exposure.conftest import NOW, WARDEN


@pytest.mark.parametrize("secret", [RECORD_PASSWORD, LANDLORD_CREDENTIAL])
def test_rule_11_the_entry_names_the_warden_who_reported_it_and_when(report, parts, secret):
    report(secret)

    [entry] = parts.record.kept
    assert f"the Warden, {WARDEN}," in entry.fact and NOW.isoformat() in entry.fact
    assert entry.at == NOW
