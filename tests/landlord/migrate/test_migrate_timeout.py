"""The instance's migrate caller waits longer than the landlord's migration can take: the code's
most for one build and one run together, with room to fetch the commit. The instance can't import
the landlord's area, so this test holds the two sides together."""

from sds.identity_and_secrets.landlord_migrate import MIGRATE_TIMEOUT
from sds.identity_and_secrets.outbound import ATTEMPTS
from sds.landlord.members_code import ARCHIVE_TIMEOUT, TIMEOUT
from sds.landlord.settings import MOST_MIGRATION


def test_the_callers_timeout_is_above_the_build_the_run_and_the_fetch():
    fetch = 2 * TIMEOUT + ATTEMPTS * ARCHIVE_TIMEOUT
    assert MIGRATE_TIMEOUT > 2 * MOST_MIGRATION.seconds + fetch
