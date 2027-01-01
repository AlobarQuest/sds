"""Rule 23, the migrate ask's part: the app's settings, its database role among them, go to the
run's container alone. No value reaches a log line or the reply, and the reply never holds the
run's output, which Docker keeps none of."""

import json

from sds.landlord.docker import Docker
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


def test_rule_23_the_settings_go_to_the_runs_environment_alone(migrating):
    assert migrating.ask(migrate_body())[0] == 200
    [build] = migrating.docker.builds
    [(name, run)] = migrating.docker.created_runs
    assert VALUE_MARK in str(run.environment.values)
    assert VALUE_MARK not in str((name, run.image, run.command, run.labels, run.network))
    assert VALUE_MARK not in str(build)


def test_rule_23_a_runs_output_is_never_kept_by_docker(docker_api):
    docker_api.replies.append((201, b'{"Id": "abc"}'))
    new = NewRun(
        image="migration-x:0",
        command=("npm", "run", "migrate"),
        environment=AppSettings({}),
        labels={},
        network="apps",
        cpu_millicores=1,
        memory_mib=1,
    )
    Docker(docker_api.path).create_run("migration-0123", new)
    assert json.loads(docker_api.asked[0][2])["HostConfig"]["LogConfig"] == {"Type": "none"}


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
