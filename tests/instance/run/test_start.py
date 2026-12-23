"""The instance's start, on a real record: its outside parts built from the settings, the placed
Bitwarden token, the Warden's stop file, and a made-up alert-hub; one pass; then SIGTERM, sent as
the runner waits, ends it.
The record is this run's own PostgreSQL test database, and Bitwarden is a fake SDK."""

import os
import signal

from sqlalchemy.engine import make_url
from structlog.testing import capture_logs

from sds.identity_and_secrets.outbound import Outbound
from sds.instance.outside import outside_parts
from sds.instance.outside_settings import (
    RECORD_DATABASE,
    RECORD_HOST,
    RECORD_PASSWORD_SECRET,
    RECORD_PORT,
    RECORD_ROLE,
)
from sds.instance.run import until_sigterm
from sds.instance.runner import Runner
from sds.instance.runner_alerts import RunnerAlert
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.instance.wardens_stop import CLEAR
from sds.instance.wiring import wire
from tests.instance.run.conftest import CREDENTIAL, MadeUpBitwarden
from tests.record.conftest import database, server

__all__ = ["database", "server"]


def test_the_instance_starts_runs_a_pass_on_its_record_and_ends_on_sigterm(
    tmp_path, values, database, hub, clock
):
    database.in_service()
    url = make_url(database.address("running"))
    path = tmp_path / "configuration.toml"
    record = {
        RECORD_HOST.name: f'"{url.host}"',
        RECORD_PORT.name: str(url.port or 5432),
        RECORD_DATABASE.name: f'"{url.database}"',
        RECORD_ROLE.name: f'"{url.username}"',
    }
    path.write_text("".join(f"{name} = {value}\n" for name, value in (values | record).items()))
    settings = read_the_instances_settings(path)
    bitwarden = MadeUpBitwarden(settings, tmp_path)
    stop_file = tmp_path / "wardens-stop"
    stop_file.write_text(f"{CLEAR}\n")

    outside = outside_parts(
        settings,
        token_file=bitwarden.token,
        sdk=lambda api, identity: bitwarden.sdk,
        outbound=Outbound(hub, sleep=lambda seconds: None),
        stop_file=stop_file,
        landlord_credential_file=tmp_path / "landlord-credential",
    )
    previous = signal.getsignal(signal.SIGTERM)
    try:
        ending = until_sigterm()

        def sigterm_then_wait(seconds):
            os.kill(os.getpid(), signal.SIGTERM)
            return ending.wait(seconds)

        with capture_logs() as logs:
            wired = wire(settings, outside, clock=clock, credential=CREDENTIAL)
            Runner(wired, clock, wait=sigterm_then_wait).run(ending)
    finally:
        signal.signal(signal.SIGTERM, previous)
    events = [log["event"] for log in logs]
    assert "a pass raised" not in events
    assert events.count("a pass ran") == 1
    assert events[-1] == "the runner ended"
    # The record holds no member, so the npm reporter and house rule 5's lane each find nothing to
    # report. No landlord credential is placed, so the record itself has no backup.
    assert {alert["title"] for alert in hub.sent if alert["status"] == "firing"} == {
        RunnerAlert.REPORT_COULDNT_CHECK.title,
        RunnerAlert.RECORD_BACKUP_MISSED.title,
    }
    assert settings.value_of(RECORD_PASSWORD_SECRET) in bitwarden.reads()
