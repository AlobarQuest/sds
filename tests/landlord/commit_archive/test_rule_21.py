"""Rule 21: a launch's start has a time limit of its own, above what the landlord may take. The
instance can't import the landlord's area, so this test holds the two sides together."""

from sds.identity_and_secrets.landlord_launch import START_TIMEOUT
from sds.identity_and_secrets.outbound import ATTEMPTS
from sds.landlord.docker import PULL_TIMEOUT
from sds.landlord.members_code import ARCHIVE_TIMEOUT, TIMEOUT


def test_rule_21_a_starts_time_limit_is_above_the_pull_and_every_try_at_the_fetch():
    assert START_TIMEOUT > PULL_TIMEOUT + ATTEMPTS * (2 * TIMEOUT + ARCHIVE_TIMEOUT)
