"""Rule 24, through the instance's runner: an exposed credential SDS can't rotate is raised to the
Warden at once and again at each interval, each time as an alert of its own, since alert-hub tells
no one of a repeat on a key whose alert is open."""

import pytest

from sds.identity_and_secrets.inventory import WARDENS_SECRETS
from tests.instance.run.test_exposure_alerts import tellings


@pytest.mark.parametrize("secret", ["made_up_secret", *WARDENS_SECRETS])
def test_rule_24_each_days_telling_is_an_alert_of_its_own(expose, record, hub, secret):
    told = expose(secret)

    told.run(2)
    assert len(told.keys) == 1
    told.a_day_later()
    told.run(2)
    assert len(told.keys) == 2
    told.a_day_later()

    first = told.keys[0]
    assert told.keys == [first, f"{first}:r1", f"{first}:r2"]
    assert [each.number for each in tellings(record)] == [1, 2, 3]
    about = [alert["message"] for alert in hub.sent if alert["key"] in told.keys]
    assert all(secret in message for message in about)


def test_rule_24_the_numbering_goes_on_from_the_record_after_a_restart(expose):
    told = expose()
    told.run()
    told.a_day_later()

    told.start()
    told.run()
    assert len(told.keys) == 2
    told.a_day_later()

    first = told.keys[0]
    assert told.keys == [first, f"{first}:r1", f"{first}:r2"]
