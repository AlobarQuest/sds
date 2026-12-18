"""The launch asks over a real local socket, against a fake Docker and a fake member's code, each
reply read by the instance's own caller's contract: start, write, run, close, read, and remove."""

import json
import threading
from dataclasses import replace

from sds.identity_and_secrets.landlord_launch import (
    REMOVE_PATH,
    START_PATH,
    Remove,
    Start,
    StartAsk,
    remove_answer_from,
    start_answer_from,
)
from sds.identity_and_secrets.landlord_launch_read import (
    MOST_FILE_BYTES,
    READ_PATH,
    ReadOut,
    read_answer_from,
)
from sds.identity_and_secrets.landlord_launch_run import (
    CLOSE_PATH,
    MOST_OUTPUT_BYTES,
    RUN_PATH,
    Close,
    Network,
    Run,
    RunAsk,
    close_answer_from,
    run_answer_from,
)
from sds.identity_and_secrets.landlord_launch_write import (
    WRITE_PATH,
    Write,
    WriteAsk,
    write_answer_from,
)
from sds.landlord.launches import MEMBERS_COPY
from sds.landlord.reaper import reap
from sds.modules.github.branch_writer import Removed, Written
from tests.landlord.conftest import MEMBERS_FILES, log_lines, start_body, started, until_done


def run_body(launch, step, *command, time_limit_s=60):
    return {"launch": launch, "step": step, "command": list(command), "time_limit_s": time_limit_s}


def write_body(launch, step, files):
    return WriteAsk(launch, step, tuple(files)).body()


def copy_of(docker, launch):
    return docker.containers_[launch].root / MEMBERS_COPY.lstrip("/")


def say(root, arguments):
    return 0, " ".join(arguments).encode()


def edit(root, arguments):
    path, text = arguments
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(text)
    return 0, b"edited\n"


def test_a_launch_is_started_written_run_closed_read_and_removed(landlord, docker):
    docker.programs |= {"say": say, "edit": edit}
    now = landlord.launches.now()
    status, body = landlord.ask(START_PATH, start_body())
    asked = StartAsk(**start_body())
    answer = start_answer_from(status, body, asked, now)
    assert answer.answer is Start.STARTED
    launch = answer.launch
    assert launch is not None
    assert (copy_of(docker, launch) / "src/app.py").read_bytes() == MEMBERS_FILES["src/app.py"][1]
    assert (copy_of(docker, launch) / "bin/run").stat().st_mode & 0o777 == 0o755

    written = [Written("src/app.py", b"print('changed')\n", "100644"), Removed("old.txt")]
    write = WriteAsk(launch, 1, tuple(written))
    status, body = landlord.ask(WRITE_PATH, write.body())
    assert write_answer_from(status, body, write).answer is Write.WRITTEN
    assert not (copy_of(docker, launch) / "old.txt").exists()

    install = RunAsk(launch, 2, ("say", "installed"), 60)
    assert landlord.ask(RUN_PATH, install.body())[0] == 202
    finished = run_answer_from(*until_done(landlord, RUN_PATH, install.body()), install)
    assert (finished.answer, finished.exit_code, finished.output) == (Run.FINISHED, 0, "installed")
    assert finished.network is Network.OPEN

    status, body = landlord.ask(CLOSE_PATH, {"launch": launch})
    assert close_answer_from(status, body, launch).answer is Close.CLOSED
    assert docker.containers_[launch].networks == [] and launch not in docker.networks_

    test = RunAsk(launch, 3, ("edit", "new/file.txt", "added"), 60)
    landlord.ask(RUN_PATH, test.body())
    finished = run_answer_from(*until_done(landlord, RUN_PATH, test.body()), test)
    assert finished.network is Network.CLOSED
    landlord.ask(RUN_PATH, RunAsk(launch, 4, ("edit", "build.log", "ignored"), 60).body())
    until_done(landlord, RUN_PATH, run_body(launch, 4, "edit", "build.log", "ignored"))

    status, body = landlord.ask(READ_PATH, {"launch": launch})
    read = read_answer_from(status, body, launch)
    assert read.answer is ReadOut.READ
    assert read.files == (
        Written("new/file.txt", b"added", "100644"),
        Removed("old.txt"),
        Written("src/app.py", b"print('changed')\n", "100644"),
    )

    status, body = landlord.ask(REMOVE_PATH, {"launch": launch})
    assert remove_answer_from(status, body, launch).answer is Remove.REMOVED
    assert launch not in docker.containers_
    status, body = landlord.ask(REMOVE_PATH, {"launch": launch})
    assert remove_answer_from(status, body, launch).answer is Remove.ALREADY_GONE
    status, body = landlord.ask(START_PATH, start_body())
    assert start_answer_from(status, body, asked, now).answer is Start.ENDED


def test_a_start_puts_in_no_secret_and_the_limits_asked_on_a_network_of_its_own(landlord, docker):
    launch = started(landlord, cpu_millicores=1500, memory_mib=3072)
    [(name, new)] = [each for each in docker.created if each[0] == launch]
    assert (new.cpu_millicores, new.memory_mib, new.network) == (1500, 3072, launch)
    assert new.image == start_body()["image"]
    assert new.command == ("sleep", "600")
    assert launch in docker.networks_
    assert docker.networks_[launch][0].startswith("10.240.")


def test_the_launch_is_labelled_with_its_client_names_and_expiry(landlord, docker):
    launch = started(landlord)
    labels = docker.containers_[launch].new.labels
    assert labels["sds.landlord.client"] == "client-a"
    assert (labels["sds.landlord.work"], labels["sds.landlord.round"]) == ("made-up-work", "1")
    assert labels["sds.landlord.number"] == "1"
    assert labels["sds.landlord.expires-at"] == "2026-12-15T20:10:00+00:00"


def test_two_launches_of_one_round_have_two_networks_from_the_range(landlord, docker):
    first, second = started(landlord, number=1), started(landlord, number=2)
    assert first != second
    assert docker.networks_[first][0] != docker.networks_[second][0]


def test_a_step_runs_while_another_is_answered_202_and_the_read_and_write_wait(landlord, docker):
    release = threading.Event()

    def blocking(root, arguments):
        release.wait(10)
        return 0, b""

    docker.programs["block"] = blocking
    launch = started(landlord)
    assert landlord.ask(RUN_PATH, run_body(launch, 1, "block"))[0] == 202
    assert landlord.ask(RUN_PATH, run_body(launch, 2, "block"))[0] == 202
    status, body = landlord.ask(READ_PATH, {"launch": launch})
    assert read_answer_from(status, body, launch).answer is ReadOut.RUNNING
    write = WriteAsk(launch, 3, (Written("a.txt", b"a", "100644"),))
    status, body = landlord.ask(WRITE_PATH, write.body())
    assert write_answer_from(status, body, write).answer is Write.RUNNING
    release.set()
    assert until_done(landlord, RUN_PATH, run_body(launch, 1, "block"))[0] == 200
    assert [command[-1] for _, command in docker.executed] == ["block"]


def test_a_command_past_its_time_limit_has_no_exit_code(landlord, docker):
    def slow(root, arguments):
        threading.Event().wait(1.1)
        return 124, b"stopped"

    docker.programs["slow"] = slow
    launch = started(landlord)
    ask = RunAsk(launch, 1, ("slow",), 1)
    landlord.ask(RUN_PATH, ask.body())
    answer = run_answer_from(*until_done(landlord, RUN_PATH, ask.body()), ask)
    assert (answer.answer, answer.exit_code, answer.timed_out) == (Run.FINISHED, None, True)
    [(_, command)] = docker.executed
    assert command == ("timeout", "-k", "5", "1s", "slow")


def test_the_end_of_a_long_output_is_kept_and_said_to_be_cut(landlord, docker):
    docker.programs["long"] = lambda root, arguments: (1, b"x" * MOST_OUTPUT_BYTES + b"the end")
    launch = started(landlord)
    ask = RunAsk(launch, 1, ("long",), 60)
    landlord.ask(RUN_PATH, ask.body())
    answer = run_answer_from(*until_done(landlord, RUN_PATH, ask.body()), ask)
    assert (answer.exit_code, answer.output_cut) == (1, True)
    assert answer.output is not None
    assert answer.output.endswith("the end") and len(answer.output) == MOST_OUTPUT_BYTES


def test_a_write_through_a_symlink_or_onto_a_folder_is_refused_and_writes_nothing(landlord, docker):
    launch = started(landlord)
    copy = copy_of(docker, launch)
    (copy / "linked").symlink_to("/etc")
    for step, path in enumerate(["linked/passwd", "src", "linked"], start=1):
        files = (Written("fine.txt", b"x", "100644"), Written(path, b"x", "100644"))
        write = WriteAsk(launch, step, files)
        status, body = landlord.ask(WRITE_PATH, write.body())
        answer = write_answer_from(status, body, write)
        assert (answer.answer, answer.path) == (Write.PATH_REFUSED, path)
    assert not (copy / "fine.txt").exists()


def test_a_written_file_is_a_regular_file_in_the_mode_asked(landlord, docker):
    launch = started(landlord)
    write = WriteAsk(launch, 1, (Written("bin/run", b"changed", "100644"),))
    status, body = landlord.ask(WRITE_PATH, write.body())
    assert write_answer_from(status, body, write).answer is Write.WRITTEN
    assert (copy_of(docker, launch) / "bin/run").stat().st_mode & 0o777 == 0o644


def test_the_read_gives_a_symlink_as_unwritable_and_a_mode_change(landlord, docker):
    launch = started(landlord)
    copy = copy_of(docker, launch)
    (copy / "README.md").chmod(0o755)
    (copy / "link").symlink_to("README.md")
    (copy / "node_modules").mkdir()
    (copy / "node_modules/ignored.js").write_text("ignored")
    status, body = landlord.ask(READ_PATH, {"launch": launch})
    read = read_answer_from(status, body, launch)
    assert read.files == (Written("README.md", MEMBERS_FILES["README.md"][1], "100755"),)
    assert read.unwritable is not None
    assert [(each.path, each.kind) for each in read.unwritable] == [("link", "a symlink")]


def test_a_start_echoes_the_launch_asked(landlord):
    status, body = landlord.ask(START_PATH, start_body(work="another-work", round=2, number=3))
    reply = json.loads(body)
    assert (status, reply["work"], reply["round"], reply["number"]) == (200, "another-work", 2, 3)


def test_a_start_a_restart_stopped_part_way_is_started_again(landlord, docker):
    launch = started(landlord)
    docker.containers_.pop(launch)
    assert launch in docker.networks_
    status, body = landlord.ask(START_PATH, start_body())
    assert (status, json.loads(body)["launch"]) == (200, launch)
    assert launch in docker.containers_


def test_a_launch_made_but_never_started_is_made_again_not_answered_started(landlord, docker):
    docker.failing = {"start"}
    landlord.ask(START_PATH, start_body())
    docker.failing = set()
    launch = started(landlord)
    docker.containers_[launch].started = False
    assert landlord.ask(START_PATH, start_body())[0] == 200
    assert docker.containers_[launch].started is True
    assert (copy_of(docker, launch) / "src/app.py").exists()


def test_a_read_past_the_contracts_caps_is_couldnt_check_before_its_read(landlord, docker):
    launch = started(landlord)
    (copy_of(docker, launch) / "big.bin").write_bytes(b"x" * (MOST_FILE_BYTES + 1))
    assert landlord.ask(READ_PATH, {"launch": launch}) == (503, b"")
    assert docker.archived == 1


def test_a_command_that_exits_as_timeout_would_within_its_limit_keeps_its_exit_code(
    landlord, docker
):
    docker.programs["quick"] = lambda root, arguments: (124, b"")
    launch = started(landlord)
    ask = RunAsk(launch, 1, ("quick",), 60)
    landlord.ask(RUN_PATH, ask.body())
    answer = run_answer_from(*until_done(landlord, RUN_PATH, ask.body()), ask)
    assert (answer.exit_code, answer.timed_out) == (124, False)


def test_a_container_of_the_launchs_name_not_the_clients_is_never_touched(landlord, docker):
    launch = started(landlord)
    docker.containers_[launch].new = replace(
        docker.containers_[launch].new, labels={"sds.landlord": "launch"}
    )
    assert landlord.ask(START_PATH, start_body()) == (503, b"")
    assert launch in docker.containers_ and launch in docker.networks_


def test_a_launch_ended_while_its_removal_failed_part_way_is_gone_and_removed_again(
    landlord, docker
):
    launch = started(landlord)
    docker.failing = {"remove_network"}
    assert landlord.ask(REMOVE_PATH, {"launch": launch}) == (503, b"")
    docker.failing = set()
    assert landlord.ask(RUN_PATH, run_body(launch, 1, "say"))[0] == 410
    assert landlord.ask(START_PATH, start_body())[0] == 410
    assert launch not in docker.containers_
    landlord.launches.now.move(601)
    assert reap(landlord.launches) == [launch]
    assert launch not in docker.networks_


def test_after_a_restart_lost_a_running_step_no_later_step_or_read_runs(landlord, docker):
    launch = started(landlord)
    journal = landlord.launches.journal
    lost = {"1": {"status": 202, "body": {"launch": launch, "step": 1}}}
    journal.write(launch, journal.read(launch) | {"steps": lost})
    assert landlord.ask(RUN_PATH, run_body(launch, 2, "say")) == (503, b"")
    assert landlord.ask(READ_PATH, {"launch": launch}) == (503, b"")
    assert docker.executed == []


def test_an_ended_launchs_steps_are_forgotten_and_its_record_is_the_landlords_alone(
    landlord, tmp_path
):
    docker = landlord.launches.docker
    docker.programs["say"] = say
    launch = started(landlord)
    landlord.ask(RUN_PATH, run_body(launch, 1, "say", "output"))
    until_done(landlord, RUN_PATH, run_body(launch, 1, "say", "output"))
    landlord.ask(REMOVE_PATH, {"launch": launch})
    assert landlord.launches.journal.read(launch)["steps"] == {}
    record = tmp_path / "state" / f"{launch}.json"
    assert record.stat().st_mode & 0o777 == 0o600


def test_a_run_that_raises_is_logged_by_its_type_and_answered_as_stopped(landlord, docker, capsys):
    def raising(root, arguments):
        raise KeyError("zz-what-the-command-said")

    docker.programs["raises"] = raising
    launch = started(landlord)
    ask = RunAsk(launch, 1, ("raises",), 60)
    landlord.ask(RUN_PATH, ask.body())
    status, _ = until_done(landlord, RUN_PATH, ask.body())
    assert status == 503
    [line] = [line for line in log_lines(capsys.readouterr()) if line["event"] == "a step raised"]
    assert (line["launch"], line["step"], line["error"]) == (launch, 1, "KeyError")
    assert "zz-what-the-command-said" not in json.dumps(line)


def test_a_step_docker_dropped_stops_every_later_step_and_read(landlord, docker):
    launch = started(landlord)
    docker.failing = {"execute"}
    landlord.ask(RUN_PATH, run_body(launch, 1, "say"))
    assert until_done(landlord, RUN_PATH, run_body(launch, 1, "say")) == (503, b"")
    docker.failing = set()
    docker.programs["say"] = say
    assert landlord.ask(RUN_PATH, run_body(launch, 2, "say")) == (503, b"")
    assert landlord.ask(WRITE_PATH, write_body(launch, 3, [Removed("old.txt")])) == (503, b"")
    assert landlord.ask(READ_PATH, {"launch": launch}) == (503, b"")
    assert docker.executed == [] and docker.archived == 0
    assert set(landlord.launches.journal.read(launch)["steps"]) == {"1"}


def test_a_step_refused_before_it_acts_leaves_later_steps_free(landlord, docker):
    docker.programs["say"] = say
    launch = started(landlord)
    (copy_of(docker, launch) / "a-folder").mkdir()
    refused = write_body(launch, 1, [Written("a-folder", b"x", "100644")])
    assert landlord.ask(WRITE_PATH, refused)[0] == 409
    landlord.ask(RUN_PATH, run_body(launch, 2, "say", "hello"))
    assert until_done(landlord, RUN_PATH, run_body(launch, 2, "say", "hello"))[0] == 200


def test_a_write_docker_failed_before_it_wrote_leaves_later_steps_free(landlord, docker):
    docker.programs["say"] = say
    launch = started(landlord)
    docker.failing = {"kind"}
    write = write_body(launch, 1, [Written("a.txt", b"x", "100644")])
    assert landlord.ask(WRITE_PATH, write) == (503, b"")
    docker.failing = set()
    landlord.ask(RUN_PATH, run_body(launch, 2, "say", "hello"))
    assert until_done(landlord, RUN_PATH, run_body(launch, 2, "say", "hello"))[0] == 200


def test_a_write_docker_failed_part_way_stops_every_later_step(landlord, docker):
    docker.programs["say"] = say
    launch = started(landlord)
    docker.failing = {"put_archive"}
    write = write_body(launch, 1, [Written("a.txt", b"x", "100644")])
    assert landlord.ask(WRITE_PATH, write) == (503, b"")
    docker.failing = set()
    assert landlord.ask(RUN_PATH, run_body(launch, 2, "say", "hello")) == (503, b"")
