"""Rule 23, the migrate ask's part: the app's settings, its database role among them, go to the
run's container alone. No value reaches a log line or the reply, and the reply never holds the
run's output."""

from sds.landlord.vendors import AppSettings, NewRun
from tests.landlord.migrate.conftest import VALUE_MARK, migrate_body


def test_rule_23_no_setting_reaches_a_log_line_or_the_reply(migrating, capfd):
    status, reply = migrating.ask(migrate_body())
    assert status == 200
    assert VALUE_MARK not in str(reply)
    assert VALUE_MARK not in capfd.readouterr().out


def test_rule_23_no_setting_reaches_a_log_line_when_the_run_fails(migrating, capfd):
    migrating.docker.failing.add("wait_run")
    assert migrating.ask(migrate_body())[0] == 503
    assert VALUE_MARK not in capfd.readouterr().out


def test_rule_23_a_runs_settings_and_container_never_show_a_value():
    settings = AppSettings({"DATABASE_URL": f"postgres://role:{VALUE_MARK}@db/app"})
    new = NewRun(
        image="migration-x:0",
        command=("npm", "run", "migrate"),
        environment=settings,
        labels={},
        network="apps",
        cpu_millicores=1,
        memory_mib=1,
    )
    assert VALUE_MARK not in repr(settings) and VALUE_MARK not in repr(new)
