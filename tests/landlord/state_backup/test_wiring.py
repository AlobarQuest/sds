"""The running landlord, built from its settings, copies its state on a schedule of its own when
backups are set, and leaves out each secret its settings name."""

import threading

from sds.identity_and_secrets.outbound import Reply
from sds.landlord.__main__ import landlord_from, schedules
from sds.landlord.settings import settings_from
from tests.landlord.conftest import FakeSender
from tests.landlord.test_settings import GOOD


def _settings(copying, **changed):
    folder = copying.folder
    return settings_from(
        GOOD
        | {
            "SDS_LANDLORD_CLIENTS": str(folder / "clients.toml"),
            "SDS_LANDLORD_CREDENTIAL_HASHES": str(folder / "hashes.json"),
            "SDS_LANDLORD_STATE": str(folder / "state"),
        }
        | changed
    )


def test_a_landlord_with_backups_set_copies_its_state_on_a_schedule(copying):
    settings = _settings(
        copying,
        SDS_LANDLORD_R2_HOST="made-up-account.r2.cloudflarestorage.com",
        SDS_LANDLORD_BACKUP_BUCKETS=str(copying.buckets),
    )
    empty = b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
    empty += b"<IsTruncated>false</IsTruncated></ListBucketResult>"
    sender = FakeSender(Reply(200, b""), Reply(200, b""), Reply(200, empty))
    served = landlord_from(settings, sender, copying.backing.docker)
    assert served.state_copies is not None
    assert served.state_copies.files.secrets == {
        settings.github_app_key,
        settings.coolify_token,
        settings.heartbeat_file,
        settings.release_heartbeat_file,
    }
    stop = threading.Event()
    stop.set()
    # Its first schedule, for one pass.
    schedules(settings, served, stop)[0]()
    assert [each.method for each in sender.sent] == ["PUT", "PUT", "GET"]
    assert all("/sds-landlords-own" in each.url for each in sender.sent)
    found = served.state_copies.look()
    assert found is not None and found.reason == ""


def test_a_landlord_with_no_backups_set_has_no_schedule_for_it(copying):
    settings = _settings(copying)
    served = landlord_from(settings, FakeSender(), copying.backing.docker)
    assert served.state_copies is None
    assert len(schedules(settings, served, threading.Event())) == 9
