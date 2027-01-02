"""Rule 21: a launch's start, a migration, and a deploy each have a time limit above what the
landlord may take, even when every request for the commit's copy is tried as often as it can be. The
instance can't import the landlord's area, so these tests hold the two sides together."""

from sds.identity_and_secrets.landlord_deploy import DEPLOY_TIMEOUT
from sds.identity_and_secrets.landlord_launch import START_TIMEOUT
from sds.identity_and_secrets.landlord_migrate import MIGRATE_TIMEOUT
from sds.identity_and_secrets.outbound import ATTEMPTS
from sds.landlord.app_images import RUNS_WITHIN_S
from sds.landlord.coolify import TIMEOUT as COOLIFY_TIMEOUT
from sds.landlord.docker import PULL_TIMEOUT
from sds.landlord.launch_network import PROBE_LIMIT
from sds.landlord.members_code import (
    ARCHIVE_TIMEOUT,
    FETCHES_AT_ONCE,
    MOST_FETCHED_ALONE,
    TIMEOUT,
)
from sds.landlord.settings import MOST_MIGRATION

# The tree, the archive's address, and each turn of the files fetched alone; then the archive.
SMALL_REQUESTS = 2 + -(-MOST_FETCHED_ALONE // FETCHES_AT_ONCE)
# The firewall's probe on the build's network, and its control.
LONGEST_PROBE = 2 * PROBE_LIMIT.total_seconds()
LONGEST_COPY = ATTEMPTS * (SMALL_REQUESTS * TIMEOUT + ARCHIVE_TIMEOUT)
# A deploy's own asks: of GitHub, the branch's token and compare; and of Coolify, one more than it
# makes: the app's image and its health check, each before the build and after it, the last look for
# a deployment under way, the name, the image read back, the start, and the last look for the image.
LONGEST_ASKS = ATTEMPTS * (2 * TIMEOUT + 10 * COOLIFY_TIMEOUT)


def test_rule_21_a_starts_time_limit_is_above_the_pull_and_the_longest_copy():
    assert START_TIMEOUT > PULL_TIMEOUT + LONGEST_COPY


def test_rule_21_a_migrations_time_limit_is_above_the_probe_build_run_and_longest_copy():
    assert MIGRATE_TIMEOUT > 2 * MOST_MIGRATION.seconds + LONGEST_COPY + LONGEST_PROBE


def test_rule_21_a_deploys_time_limit_is_above_the_copy_probe_build_and_its_waits():
    build = LONGEST_COPY + LONGEST_PROBE + MOST_MIGRATION.seconds
    assert DEPLOY_TIMEOUT > build + RUNS_WITHIN_S + LONGEST_ASKS
