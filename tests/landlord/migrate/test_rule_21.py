"""Rule 21, the migrate ask's part: asked again with the same ask id, the landlord gives the first
reply and runs nothing again; a run started and never seen to end is couldn't check each time, and
never run again; one that failed before its container started is tried whole again; an ask id
recorded for another run is `400`."""

from tests.landlord.migrate.conftest import done, migrate_body


def test_rule_21_an_ask_asked_again_gives_the_first_reply_and_runs_nothing_again(migrating):
    migrating.docker.run_exit = 2
    assert migrating.ask(migrate_body()) == (200, done(exit_code=2))
    migrating.docker.run_exit = 0
    assert migrating.ask(migrate_body()) == (200, done(exit_code=2))
    assert len(migrating.docker.started_runs) == 1 and len(migrating.docker.builds) == 1


def test_rule_21_a_run_never_seen_to_end_is_couldnt_check_and_never_run_again(migrating):
    migrating.docker.failing.add("wait_run")
    assert migrating.ask(migrate_body())[0] == 503
    migrating.docker.failing.clear()
    assert migrating.ask(migrate_body())[0] == 503
    assert len(migrating.docker.started_runs) == 1 and len(migrating.docker.builds) == 1


def test_rule_21_a_run_that_failed_before_its_container_started_is_tried_again(migrating):
    migrating.docker.failing.add("build_image")
    assert migrating.ask(migrate_body())[0] == 503
    migrating.docker.failing.clear()
    assert migrating.ask(migrate_body()) == (200, done())
    assert len(migrating.docker.started_runs) == 1


def test_rule_21_an_ask_id_asked_again_for_another_run_is_malformed(migrating):
    assert migrating.ask(migrate_body())[0] == 200
    assert migrating.ask(migrate_body(commit="f" * 40))[0] == 400
    assert len(migrating.docker.started_runs) == 1


def test_rule_21_a_start_docker_failed_is_never_run_again_since_it_may_have_started(migrating):
    migrating.docker.failing.add("start_run")
    assert migrating.ask(migrate_body())[0] == 503
    migrating.docker.failing.clear()
    assert migrating.ask(migrate_body())[0] == 503
    assert migrating.docker.started_runs == [] and len(migrating.docker.builds) == 1
