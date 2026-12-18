"""Rule 32, the migrations' part: their limits only narrow. Each is a whole number no more than the
code's own most, the three are set together or not at all, a setting that can't be read refuses
the start, naming it, and with none set no migration is run. None has a default."""

import pytest

from sds.landlord.settings import (
    MOST_MIGRATION,
    MigrationSettings,
    SettingError,
    settings_from,
)
from tests.landlord.test_settings import GOOD

MIGRATIONS = {
    "SDS_LANDLORD_MIGRATION_CPU_MILLICORES": "1000",
    "SDS_LANDLORD_MIGRATION_MEMORY_MIB": "1024",
    "SDS_LANDLORD_MIGRATION_SECONDS": "600",
}


def test_rule_32_unset_migrations_run_nothing():
    assert settings_from(GOOD).migrations is None


def test_rule_32_migrations_set_are_read_with_their_limits():
    assert settings_from(GOOD | MIGRATIONS).migrations == MigrationSettings(1000, 1024, 600)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("SDS_LANDLORD_MIGRATION_CPU_MILLICORES", str(MOST_MIGRATION.cpu_millicores + 1)),
        ("SDS_LANDLORD_MIGRATION_MEMORY_MIB", "0"),
        ("SDS_LANDLORD_MIGRATION_SECONDS", str(MOST_MIGRATION.seconds + 1)),
        ("SDS_LANDLORD_MIGRATION_SECONDS", "ten minutes"),
    ],
)
def test_rule_32_a_limit_past_the_codes_most_or_unreadable_is_refused_by_name(name, value):
    with pytest.raises(SettingError) as raised:
        settings_from(GOOD | MIGRATIONS | {name: value})
    assert raised.value.settings == (name,)


def test_rule_32_one_limit_set_without_the_others_refuses_naming_each_of_them():
    with pytest.raises(SettingError) as raised:
        settings_from(GOOD | {"SDS_LANDLORD_MIGRATION_SECONDS": "600"})
    assert sorted(raised.value.settings) == sorted(MIGRATIONS)
