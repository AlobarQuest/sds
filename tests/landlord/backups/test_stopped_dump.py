"""A dump past its size cap is stopped in the database's container, not only left unread: Docker
runs an exec's command on after its caller has gone, reading what it writes and dropping it. Here
each command runs as a real process, under a stand-in that does the same."""

import io
import os
import subprocess
import threading
import time
from pathlib import Path

import pytest

from sds.landlord.backup_settings import BackupSettings
from sds.landlord.dumps import DumpFailed, Source, dump_into
from sds.landlord.vendors import Executed, PastCap

MOST = 100_000
# Each dump here writes a piece at a time for several seconds, longer than any wait in these tests.
ENDLESS = """
echo $$ > "$PIDS/$$"
i=0
while [ $i -lt 600 ]; do head -c 5000 /dev/zero || exit 1; sleep 0.01; i=$((i + 1)); done
"""


class RunsOn:
    """Docker's exec as it is once its caller stops reading: the rest is read and dropped."""

    def __init__(self, folder):
        self.settings = {"POSTGRES_USER": "made-up", "POSTGRES_DB": "made-up"}
        self.settings |= {"PATH": f"{folder}:{os.environ['PATH']}", "PIDS": str(folder / "pids")}
        self.started = []

    def execute_into(self, name, command, into, timeout, cap):
        ran = subprocess.Popen(
            command, env=self.settings, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        )
        self.started.append(ran)
        assert ran.stdout is not None
        written = 0
        while piece := os.read(ran.stdout.fileno(), 65536):
            written += len(piece)
            if written > cap:
                threading.Thread(target=ran.stdout.read, daemon=True).start()
                raise PastCap("past the cap")
            into.write(piece)
        return Executed(ran.wait(), b"", False)


@pytest.fixture
def container(tmp_path):
    (tmp_path / "pids").mkdir()
    # `psql` here runs the `pg_dump` its script would, as its child, as the real one does.
    psql = 'cat > /dev/null\necho "{}"\npg_dump || exit 3'
    for name, script in (("pg_dump", ENDLESS), ("psql", psql)):
        (tmp_path / name).write_text(f"#!/bin/sh\n{script}\n")
        (tmp_path / name).chmod(0o755)
    docker = RunsOn(tmp_path)
    yield docker, tmp_path
    for ran in docker.started:
        ran.wait(timeout=60)


def running(folder):
    """Each dump started here that still runs, by its process id."""
    ids = [each.name for each in (folder / "pids").iterdir()]
    assert ids, "no dump ran"
    return [each for each in ids if _runs(Path("/proc") / each / "stat")]


def _runs(stat):
    try:
        return stat.read_text().rpartition(")")[2].split()[0] != "Z"
    except FileNotFoundError:
        return False


def dump(docker, record):
    settings = BackupSettings(Path("/made-up"), MOST, 60, 14)
    into = io.BytesIO()
    return dump_into(into, docker, settings, Source("client-a", "a-database", "dbuuida1", record))


@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="couldn't check: no /proc here")
@pytest.mark.parametrize("record", [None, "sds_record"])
def test_a_dump_past_the_cap_has_stopped_by_the_time_its_refused(container, record):
    docker, folder = container
    began = time.monotonic()
    with pytest.raises(PastCap):
        dump(docker, record)
    assert running(folder) == []
    assert time.monotonic() - began < 15


@pytest.mark.parametrize(("size", "fits"), [(MOST, True), (MOST + 1, False)])
def test_a_dump_of_exactly_the_cap_is_whole_and_one_byte_more_is_refused(container, size, fits):
    docker, folder = container
    (folder / "pg_dump").write_text(f"#!/bin/sh\nhead -c {size} /dev/zero\n")
    if fits:
        assert dump(docker, None).body.size == size
    else:
        with pytest.raises(PastCap):
            dump(docker, None)


@pytest.mark.parametrize("record", [None, "sds_record"])
def test_a_dump_that_fails_keeps_its_exit_code(container, record):
    docker, folder = container
    (folder / "pg_dump").write_text("#!/bin/sh\necho half a dump\nexit 9\n")
    with pytest.raises(DumpFailed, match="exited 9" if record is None else "exited 3"):
        dump(docker, record)


def test_a_dump_whose_end_was_lost_on_its_way_out_is_failed(container):
    docker, folder = container
    (folder / "pg_dump").write_text("#!/bin/sh\necho made up\n")
    (folder / "head").write_text("#!/bin/sh\ncat > /dev/null\nexit 1\n")
    (folder / "head").chmod(0o755)
    with pytest.raises(DumpFailed, match="exited 1"):
        dump(docker, None)
