"""Rule 21: any ask can be made a second time without doing harm. Each of the three asks named by a
resource, asked again, gives the same answer, and asks the vendor for the same thing again. A
launch's start answers the same launch again, and each of its steps is done once; a start asked
again for a launch whose container stopped, or went, after a step keeps its record and rebuilds
nothing."""

import json

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.landlord_launch import REMOVE_PATH, START_PATH
from sds.identity_and_secrets.landlord_launch_run import CLOSE_PATH, RUN_PATH
from sds.identity_and_secrets.landlord_launch_write import WRITE_PATH, WriteAsk
from sds.identity_and_secrets.landlord_set import SET_PATH
from sds.landlord import launch_steps as steps
from sds.modules.github.branch_writer import Written
from tests.landlord.conftest import COMMIT, fake_launches, start_body, started, until_done


def test_rule_21_a_token_asked_for_again_is_a_new_token_for_the_same_repository(landlord):
    first = landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"})
    second = landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"})
    assert (first[0], second[0]) == (200, 200)
    assert json.loads(first[1])["repository"] == json.loads(second[1])["repository"]
    assert landlord.tokens.asked[0] == landlord.tokens.asked[1]


def test_rule_21_a_deploy_asked_for_again_is_started_again_at_the_same_commit(landlord):
    ask = {"resource": "a-web-app", "commit": COMMIT}
    first, second = landlord.ask(DEPLOY_PATH, ask), landlord.ask(DEPLOY_PATH, ask)
    assert first == second
    assert first[0] == 202
    assert landlord.hosting.deployed == [("appuuida1", COMMIT)] * 2


def test_rule_21_a_set_asked_for_again_is_set_again_and_the_last_set_stands(landlord):
    ask = {"resource": "a-web-app", "name": "MADE_UP", "value": "one"}
    first, second = landlord.ask(SET_PATH, ask), landlord.ask(SET_PATH, ask)
    assert first == second
    assert first[0] == 200
    assert landlord.ask(SET_PATH, ask | {"value": "two"})[0] == 200
    assert landlord.hosting.variables[-1] == ("appuuida1", "MADE_UP", "two")


def test_rule_21_a_start_asked_again_answers_the_same_launch_and_starts_nothing(landlord):
    first = landlord.ask(START_PATH, start_body())
    second = landlord.ask(START_PATH, start_body())
    assert first == second and first[0] == 200
    assert len(landlord.launches.docker.containers_) == 1


def test_rule_21_a_run_asked_again_answers_its_one_run_and_never_runs_it_again(landlord):
    docker = landlord.launches.docker
    docker.programs["say"] = lambda root, arguments: (0, b"once")
    launch = started(landlord)
    ask = {"launch": launch, "step": 1, "command": ["say"], "time_limit_s": 60}
    landlord.ask(RUN_PATH, ask)
    first = until_done(landlord, RUN_PATH, ask)
    assert landlord.ask(RUN_PATH, ask) == first
    assert landlord.ask(RUN_PATH, ask | {"command": ["say", "other"]}) == first
    assert len(docker.executed) == 1


def test_rule_21_a_write_asked_again_never_undoes_a_later_one(landlord):
    launch = started(landlord)
    first = WriteAsk(launch, 1, (Written("a.txt", b"first", "100644"),))
    later = WriteAsk(launch, 2, (Written("a.txt", b"later", "100644"),))
    answered = landlord.ask(WRITE_PATH, first.body())
    landlord.ask(WRITE_PATH, later.body())
    assert landlord.ask(WRITE_PATH, first.body()) == answered
    root = landlord.launches.docker.containers_[launch].root
    assert (root / "work/a.txt").read_bytes() == b"later"


def test_rule_21_a_step_kept_outlives_a_restart(landlord, tmp_path):
    launch = started(landlord)
    write = WriteAsk(launch, 1, (Written("a.txt", b"first", "100644"),))
    status, body = landlord.ask(WRITE_PATH, write.body())
    root = landlord.launches.docker.containers_[launch].root
    (root / "work/a.txt").write_bytes(b"changed since")
    launches = landlord.launches
    restarted = fake_launches(tmp_path, docker=launches.docker, code=launches.code)
    again = steps.write(restarted, "client-a", write)
    assert (again.status, again.body) == (status, json.loads(body))
    assert (root / "work/a.txt").read_bytes() == b"changed since"


def test_rule_21_a_step_running_when_the_landlord_restarted_is_never_run_again(landlord):
    launch = started(landlord)
    landlord.launches.journal.write(
        launch,
        landlord.launches.journal.read(launch)
        | {"steps": {"1": {"status": 202, "body": {"launch": launch, "step": 1}}}},
    )
    ask = {"launch": launch, "step": 1, "command": ["say"], "time_limit_s": 60}
    assert landlord.ask(RUN_PATH, ask) == (503, b"")
    assert landlord.launches.docker.executed == []


def test_rule_21_a_close_and_a_remove_asked_again_are_closed_and_gone(landlord):
    launch = started(landlord)
    assert landlord.ask(CLOSE_PATH, {"launch": launch})[0] == 200
    assert landlord.ask(CLOSE_PATH, {"launch": launch})[0] == 200
    assert landlord.ask(REMOVE_PATH, {"launch": launch})[0] == 200
    assert landlord.ask(REMOVE_PATH, {"launch": launch})[0] == 410


def test_rule_21_a_start_asked_again_after_its_container_stopped_keeps_its_steps(landlord):
    docker = landlord.launches.docker
    launch = started(landlord)
    write = WriteAsk(launch, 1, (Written("a.txt", b"first", "100644"),))
    assert landlord.ask(WRITE_PATH, write.body())[0] == 200
    kept = landlord.launches.journal.read(launch)
    docker.containers_[launch].started = False
    assert landlord.ask(START_PATH, start_body()) == (503, b"")
    assert landlord.ask(START_PATH, start_body()) == (503, b"")
    assert landlord.launches.journal.read(launch) == kept
    assert (docker.containers_[launch].root / "work/a.txt").read_bytes() == b"first"
    assert len(docker.created) == 3


def test_rule_21_a_start_asked_again_after_its_container_went_is_gone_and_keeps_its_steps(
    landlord,
):
    docker = landlord.launches.docker
    launch = started(landlord)
    write = WriteAsk(launch, 1, (Written("a.txt", b"first", "100644"),))
    assert landlord.ask(WRITE_PATH, write.body())[0] == 200
    kept = landlord.launches.journal.read(launch)
    docker.remove_container(launch)
    assert landlord.ask(START_PATH, start_body())[0] == 410
    assert landlord.ask(START_PATH, start_body())[0] == 410
    assert landlord.launches.journal.read(launch) == kept | {"ended": True}
    assert launch not in docker.containers_ and len(docker.created) == 3
