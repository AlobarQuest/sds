"""Rule 32, the backup's part: its settings only narrow. Each cap and limit is a whole number no
more than the code's own most, a setting that can't be read refuses the start, naming it, and
with the backup settings unset no database is backed up."""

from pathlib import Path

import pytest

from sds.landlord.backup_settings import (
    MOST_DUMP_BYTES,
    MOST_DUMP_SECONDS,
    MOST_RETENTION_DAYS,
    BackupSettings,
)
from sds.landlord.settings import SettingError, settings_from
from tests.landlord.test_settings import GOOD

BACKUPS = {
    "SDS_LANDLORD_R2_HOST": "made-up-account.r2.cloudflarestorage.com",
    "SDS_LANDLORD_BACKUP_BUCKETS": "/made-up/buckets.toml",
}


def test_rule_32_unset_backups_back_up_nothing():
    settings = settings_from(GOOD)
    assert (settings.backups, settings.r2_host) == (None, None)


def test_rule_32_backups_set_are_read_with_their_caps():
    given = GOOD | BACKUPS | {"SDS_LANDLORD_BACKUP_BYTES": "1024"}
    settings = settings_from(given | {"SDS_LANDLORD_BACKUP_RETENTION_DAYS": "7"})
    assert settings.r2_host == BACKUPS["SDS_LANDLORD_R2_HOST"]
    assert settings.backups is not None
    assert settings.backups.buckets == Path("/made-up/buckets.toml")
    assert (settings.backups.most_bytes, settings.backups.retention_days) == (1024, 7)
    assert isinstance(settings.backups, BackupSettings)


@pytest.mark.parametrize(
    "name, value",
    [
        ("SDS_LANDLORD_BACKUP_BYTES", str(MOST_DUMP_BYTES + 1)),
        ("SDS_LANDLORD_BACKUP_BYTES", "0"),
        ("SDS_LANDLORD_BACKUP_SECONDS", str(MOST_DUMP_SECONDS + 1)),
        ("SDS_LANDLORD_BACKUP_RETENTION_DAYS", str(MOST_RETENTION_DAYS + 1)),
        ("SDS_LANDLORD_BACKUP_RETENTION_DAYS", "a week"),
        ("SDS_LANDLORD_R2_HOST", "https://made-up-account.r2.cloudflarestorage.com"),
        ("SDS_LANDLORD_BACKUP_BUCKETS", "buckets.toml"),
    ],
)
def test_rule_32_a_setting_past_the_codes_most_or_unreadable_refuses_naming_it(name, value):
    with pytest.raises(SettingError) as refused:
        settings_from(GOOD | BACKUPS | {name: value})
    assert refused.value.settings == (name,)


@pytest.mark.parametrize("given", list(BACKUPS))
def test_rule_32_one_backup_setting_without_the_other_refuses_naming_both(given):
    with pytest.raises(SettingError) as refused:
        settings_from(GOOD | {given: BACKUPS[given]})
    assert set(refused.value.settings) == set(BACKUPS)
