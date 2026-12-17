"""A launch's steps: running one command in it (`landlord_launch_run`) and writing files into it
(`landlord_launch_write`), from one sequence of steps for each launch.

Each step is done once (rule 21): its one answer is kept in the launch's record, and asking again
for the same launch and step answers it, whatever the ask, without doing anything again. Only one
step is done in a launch at a time: while one runs, another is answered `202` and not started, and
the caller asks again later. A step the landlord was running when it restarted can't be finished,
and may still run, so it, and every later step or read of that launch, is couldn't check. So is
every later step or read of a launch with a step whose effect is unknown, kept so: a run answered
couldn't check, whose command may have started and may still run, as one whose exec Docker dropped
would; or a write Docker failed once it had begun to write (`unsettled`). A write Docker failed
before it wrote changed nothing, and leaves later steps free.

- A run is started on a thread of its own and answered `202`. Its command runs with no shell, in
  the member's copy, under coreutils' `timeout`, so it's stopped when its time limit passes. It
  timed out when `timeout` exits as it does once it stops a command and the limit has passed by
  the landlord's own clock; a command stopped so has no exit code. Its output
  is the end of its two streams together, at most `MOST_OUTPUT_BYTES` as UTF-8.
- A write checks each path in the container first: a path through a symlink, or there as anything
  but a regular file, is refused (409) and nothing is written. Then it puts every written file in
  at once, each a regular file in the mode asked, and removes each removed path with `rm -f`.
"""

import io
import tarfile
import threading
import time
from collections.abc import Callable
from typing import Final

from sds.identity_and_secrets.landlord_launch import LAUNCH_KEY
from sds.identity_and_secrets.landlord_launch_read import FILES_KEY, PATH_KEY, REMOVED_KEY
from sds.identity_and_secrets.landlord_launch_run import (
    COMMAND_KEY,
    EXIT_CODE_KEY,
    FINISHED_STATUS,
    MOST_OUTPUT_BYTES,
    NETWORK_KEY,
    OUTPUT_CUT_KEY,
    OUTPUT_KEY,
    RUNNING_STATUS,
    STEP_KEY,
    Network,
    RunAsk,
)
from sds.identity_and_secrets.landlord_launch_write import (
    BLOB_KEY,
    PATH_REFUSED_STATUS,
    WRITTEN_STATUS,
    WriteAsk,
)
from sds.landlord.answers import COULDNT_CHECK, Answer
from sds.landlord.journal import BODY, REASON, STATUS, STEPS, UNKNOWN, JournalError
from sds.landlord.launches import MEMBERS_COPY, Launches, owned, unsettled
from sds.landlord.logs import log
from sds.landlord.vendors import PathKind, VendorFailed
from sds.modules.github.branch_writer import Removed, Written, blob_id

# The time `timeout` gives a command after its stop signal before it kills it.
KILL_AFTER_S: Final = 5
# What `timeout` exits with once it stops a command: its own code, or a killed one's.
TIMED_OUT_CODES: Final = frozenset({124, 128 + 9})
# How much longer than its time limit the landlord waits on a command's end.
ALLOWANCE_S: Final = 30
REMOVE_LIMIT_S: Final = 60
LOST: Final = "the landlord restarted while this step ran, so its answer is lost"
STOPPED: Final = "the step stopped part way, on an error the landlord's log names"


def run(launches: Launches, client: str, ask: RunAsk) -> Answer:
    def act(network: Network) -> Answer:
        thread = threading.Thread(target=_run, args=(launches, ask, network), daemon=True)
        thread.start()
        return _stepped(RUNNING_STATUS, ask.launch, ask.step)

    return _step(launches, client, ask.launch, ask.step, act)


def write(launches: Launches, client: str, ask: WriteAsk) -> Answer:
    def act(network: Network) -> Answer:
        answer, unknown = Answer(COULDNT_CHECK, resource=ask.launch, reason=STOPPED), True
        try:
            answer, unknown = _write(launches, ask)
        finally:
            _finish(launches, ask.launch, ask.step, answer, unknown=unknown)
        return answer

    return _step(launches, client, ask.launch, ask.step, act)


def _step(
    launches: Launches, client: str, launch: str, step: int, act: Callable[[Network], Answer]
) -> Answer:
    """The step's one answer: the one kept, `202` while another step runs, or what `act` does.
    `act` is given the launch's network, and runs with the step marked as running, which it ends
    with `_finish`."""
    with launches.lock(launch):
        found = owned(launches, client, launch)
        if isinstance(found, Answer):
            return found
        record = launches.journal.read(launch) or {}
        kept = record.get(STEPS, {}).get(str(step))
        if kept is not None:
            return _kept(launches, launch, step, kept)
        unknown = unsettled(launches, launch)
        if unknown is not None:
            return Answer(COULDNT_CHECK, resource=launch, reason=unknown)
        if launch in launches.running:
            return _stepped(RUNNING_STATUS, launch, step)
        _keep(launches, launch, step, _stepped(RUNNING_STATUS, launch, step))
        launches.running[launch] = step
        network = Network.OPEN if found.networks else Network.CLOSED
    return act(network)


def _finish(launches: Launches, launch: str, step: int, answer: Answer, *, unknown: bool) -> None:
    """Keeps the step's one answer, and whether its effect on the launch is unknown, and takes it
    off as running."""
    with launches.lock(launch):
        try:
            _keep(launches, launch, step, answer, unknown=unknown)
        except JournalError as error:
            # Not swallowed: logged, and the step stays marked as running in the record, which
            # answers it as lost from now on.
            log("a step's answer can't be kept", launch=launch, step=step, reason=str(error))
        launches.running.pop(launch, None)


def _kept(launches: Launches, launch: str, step: int, kept: dict) -> Answer:
    status = int(kept[STATUS])
    if status == RUNNING_STATUS and launches.running.get(launch) != step:
        return Answer(COULDNT_CHECK, resource=launch, reason=LOST)
    return Answer(status, kept.get(BODY), launch, kept.get(REASON, ""))


def _keep(
    launches: Launches, launch: str, step: int, answer: Answer, *, unknown: bool = False
) -> None:
    record = launches.journal.read(launch) or {}
    steps = dict(record.get(STEPS, {}))
    kept = {STATUS: answer.status, BODY: answer.body, REASON: answer.reason}
    steps[str(step)] = kept | ({UNKNOWN: True} if unknown else {})
    launches.journal.write(launch, record | {STEPS: steps})


def _stepped(status: int, launch: str, step: int) -> Answer:
    return Answer(status, {LAUNCH_KEY: launch, STEP_KEY: step}, launch)


def _run(launches: Launches, ask: RunAsk, network: Network) -> None:
    answer = Answer(COULDNT_CHECK, resource=ask.launch, reason=STOPPED)
    try:
        answer = _ran(launches, ask, network)
    except Exception as error:
        # Swallowed on purpose: the step's thread has no caller to raise to. The error is logged,
        # by its type alone, since its text can quote the command's output, and the step is
        # answered as stopped, which names this line.
        log("a step raised", launch=ask.launch, step=ask.step, error=type(error).__name__)
    finally:
        # A command that may have started may still run, so its effect is unknown.
        _finish(launches, ask.launch, ask.step, answer, unknown=answer.status == COULDNT_CHECK)


def _ran(launches: Launches, ask: RunAsk, network: Network) -> Answer:
    command = ("timeout", "-k", str(KILL_AFTER_S), f"{ask.time_limit_s}s", *ask.command)
    began = time.monotonic()
    try:
        executed = launches.docker.execute(
            ask.launch,
            command,
            MEMBERS_COPY,
            ask.time_limit_s + KILL_AFTER_S + ALLOWANCE_S,
            MOST_OUTPUT_BYTES,
        )
    except VendorFailed as error:
        return Answer(COULDNT_CHECK, resource=ask.launch, reason=str(error))
    elapsed = time.monotonic() - began
    timed_out = executed.exit_code in TIMED_OUT_CODES and elapsed >= ask.time_limit_s
    output, cut = output_text(executed.output, executed.cut)
    body = {
        LAUNCH_KEY: ask.launch,
        STEP_KEY: ask.step,
        COMMAND_KEY: list(ask.command),
        EXIT_CODE_KEY: None if timed_out else executed.exit_code,
        OUTPUT_KEY: output,
        OUTPUT_CUT_KEY: cut,
        NETWORK_KEY: network.value,
    }
    return Answer(FINISHED_STATUS, body, ask.launch)


def output_text(output: bytes, cut: bool) -> tuple[str, bool]:
    """The output as text of at most `MOST_OUTPUT_BYTES` bytes as UTF-8, its end kept."""
    text = output.decode("utf-8", "replace")
    encoded = text.encode()
    if len(encoded) <= MOST_OUTPUT_BYTES:
        return text, cut
    return encoded[-MOST_OUTPUT_BYTES:].decode("utf-8", "ignore"), True


def _write(launches: Launches, ask: WriteAsk) -> tuple[Answer, bool]:
    """The write's answer, and whether its effect on the launch is unknown: Docker failed once it
    had begun to write, so some of the files may be written."""
    try:
        refused = _refused_path(launches, ask)
    except VendorFailed as error:
        return Answer(COULDNT_CHECK, resource=ask.launch, reason=str(error)), False
    if refused is not None:
        return refused, False
    try:
        return _written(launches, ask), False
    except VendorFailed as error:
        return Answer(COULDNT_CHECK, resource=ask.launch, reason=str(error)), True


def _refused_path(launches: Launches, ask: WriteAsk) -> Answer | None:
    """The refusal of the first path not reached through folders alone, or None."""
    for change in ask.files:
        if not _writable(launches, ask.launch, change.path):
            body = {LAUNCH_KEY: ask.launch, STEP_KEY: ask.step, PATH_KEY: change.path}
            return Answer(PATH_REFUSED_STATUS, body, ask.launch)
    return None


def _written(launches: Launches, ask: WriteAsk) -> Answer:
    """Writes and removes each path asked; its answer."""
    written = [change for change in ask.files if isinstance(change, Written)]
    removed = [change.path for change in ask.files if isinstance(change, Removed)]
    if written:
        launches.docker.put_archive(ask.launch, MEMBERS_COPY, _archive(written))
    if removed:
        executed = launches.docker.execute(
            ask.launch, ("rm", "-f", "--", *removed), MEMBERS_COPY, REMOVE_LIMIT_S, 4096
        )
        if executed.exit_code != 0:
            raise VendorFailed(f"removing the paths asked exited {executed.exit_code}")
    entries = [
        {PATH_KEY: change.path, BLOB_KEY: blob_id(change.content)}
        if isinstance(change, Written)
        else {PATH_KEY: change.path, REMOVED_KEY: True}
        for change in ask.files
    ]
    body = {LAUNCH_KEY: ask.launch, STEP_KEY: ask.step, FILES_KEY: entries}
    return Answer(WRITTEN_STATUS, body, ask.launch)


def _writable(launches: Launches, launch: str, path: str) -> bool:
    """Whether `path` in the member's copy is reached through folders alone, and is nothing or a
    regular file: each folder on the way is looked at in the container, not followed."""
    segments = path.split("/")
    for depth in range(1, len(segments) + 1):
        kind = launches.docker.kind(launch, "/".join([MEMBERS_COPY, *segments[:depth]]))
        if kind is None:
            return True
        if kind is not (PathKind.FILE if depth == len(segments) else PathKind.FOLDER):
            return False
    return True


def _archive(written: list[Written]) -> bytes:
    archived = io.BytesIO()
    with tarfile.open(fileobj=archived, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for change in written:
            member = tarfile.TarInfo(change.path)
            member.mode = 0o755 if change.mode == "100755" else 0o644
            member.size = len(change.content)
            tar.addfile(member, io.BytesIO(change.content))
    return archived.getvalue()
