"""Which of Make's answers give the work out as stuck, with which line, and the line again for the
account of work closed or cancelled while it's stuck at Make (D-151).

Work is stuck at Make when the toolchain module finds no manifest or refuses it, the landlord
answers the launch ended or refuses it, the install's run is gone or refused, the install finished
with an exit code other than 0 or timed out, the close finds the launch gone or is refused, or the
round's write finds the launch gone, is refused, or finds the launch's files hold a symlink, or the
install changed nothing and the head's lock file doesn't hold exactly the approved version (D-165).
Each line is fixed words that say what SDS knows, never that the update can't be applied, and none
holds a reply's words, a path, the dependency, the repository, or the install's output (rule 23).

`stuck_line` reads the line again from the record: the stuck call's own kept ask and its reply,
read strictly by the call's reader (rule 30), as the stage read them. A call it can't place, or an
ask or reply it can't read, gives `COULDNT_SAY`, never a guess (build quality 2), so the Warden's
close of stuck work is never refused for it.
"""

from collections.abc import Callable
from typing import Final

from sds.identity_and_secrets import launch_call, launch_run_call
from sds.identity_and_secrets.landlord_launch import Start
from sds.identity_and_secrets.landlord_launch_run import Close, Run, RunAnswer
from sds.make.names import CLOSE, INSTALL, LOCK, SPEC_FORM, START, WRITE, in_round
from sds.modules.github import locked_version_call, round_write_call
from sds.modules.github.answers import CouldntCheck, Read
from sds.modules.github.round_write import RoundWrite
from sds.modules.toolchain import spec_form_call
from sds.modules.toolchain.spec_form_read import SpecFormRead
from sds.orchestrator.entries import Called, Replied
from sds.orchestrator.stage_contract import Given
from sds.orchestrator.this_round import TRIES, try_name

STUCK: Final = "so the work is stuck at Make"
NO_MANIFEST_LINE: Final = f"the toolchain module found no manifest at the head, {STUCK}"
MANIFEST_REFUSED_LINE: Final = f"the toolchain module refused the member's manifest, {STUCK}"
LAUNCH_GONE_LINE: Final = f"the launch was gone before the install finished, {STUCK}"
LANDLORD_REFUSED_LINE: Final = f"the landlord refused the launch, {STUCK}"
INSTALL_FAILED_LINE: Final = f"the install failed, {STUCK}"
INSTALL_TIMED_OUT_LINE: Final = f"the install timed out, {STUCK}"
COMMIT_GONE_LINE: Final = f"the launch was gone before the round's commit was written, {STUCK}"
WRITE_REFUSED_LINE: Final = f"the round's write was refused, {STUCK}"
UNWRITABLE_LINE: Final = f"the launch's files couldn't be written as a commit, {STUCK}"
LOCK_STUCK_LINE: Final = (
    "the install changed nothing, and the starting commit's lock file doesn't hold the approved "
    f"version, {STUCK}"
)
COULDNT_SAY: Final = "SDS couldn't read again why the work is stuck at Make"

FORM_STUCK: Final = {
    SpecFormRead.NO_MANIFEST: NO_MANIFEST_LINE,
    SpecFormRead.REFUSED: MANIFEST_REFUSED_LINE,
}
START_STUCK: Final = {Start.ENDED: LAUNCH_GONE_LINE, Start.REFUSED: LANDLORD_REFUSED_LINE}
RUN_STUCK: Final = {Run.GONE: LAUNCH_GONE_LINE, Run.REFUSED: LANDLORD_REFUSED_LINE}
CLOSE_STUCK: Final = {Close.GONE: COMMIT_GONE_LINE, Close.REFUSED: LANDLORD_REFUSED_LINE}
WRITE_STUCK: Final = {
    RoundWrite.GONE: COMMIT_GONE_LINE,
    RoundWrite.REFUSED: WRITE_REFUSED_LINE,
    RoundWrite.UNWRITABLE: UNWRITABLE_LINE,
}


def run_line(answer: RunAnswer) -> str | None:
    """The stuck line of a run's answer; None while it runs, and for an install that finished with
    exit code 0."""
    if answer.answer is not Run.FINISHED:
        return RUN_STUCK.get(answer.answer)
    if answer.timed_out is True:
        return INSTALL_TIMED_OUT_LINE
    return None if answer.exit_code == 0 else INSTALL_FAILED_LINE


def _form(ask: str, replied: Replied) -> str | None:
    return FORM_STUCK.get(spec_form_call.read_reply(replied.reply.data, ask).answer)


def _start(ask: str, replied: Replied) -> str | None:
    asked = launch_call.start_asked(ask)
    return START_STUCK.get(
        launch_call.read_start_reply(replied.reply.data, asked, replied.at).answer
    )


def _run(ask: str, replied: Replied) -> str | None:
    return run_line(
        launch_run_call.read_run_reply(replied.reply.data, launch_run_call.run_asked(ask))
    )


def _close(ask: str, replied: Replied) -> str | None:
    launch = launch_run_call.close_asked(ask)
    return CLOSE_STUCK.get(launch_run_call.read_close_reply(replied.reply.data, launch).answer)


def _write(ask: str, replied: Replied) -> str | None:
    asked = round_write_call.asked(ask)
    return WRITE_STUCK.get(round_write_call.read_reply(replied.reply.data, asked).answer)


def _lock(ask: str, replied: Replied) -> str | None:
    """The lock read's line. Make gives the work out as stuck on the lock read only when its answer
    isn't exactly the approved version, so any answer but couldn't check is that line."""
    name, base, commit = locked_version_call.asked(ask)
    read = locked_version_call.read_reply(replied.reply.data, name, base, commit)[0]
    return None if read.answer is Read.COULDNT_CHECK else LOCK_STUCK_LINE


READS: Final[dict[str, Callable[[str, Replied], str | None]]] = {
    SPEC_FORM: _form,
    START: _start,
    INSTALL: _run,
    CLOSE: _close,
    WRITE: _write,
    LOCK: _lock,
}


def stuck_line(given: Given, stuck_on: str) -> str:
    """The line Make gave when it gave the work out as stuck on its call named `stuck_on` in the
    given round, or `COULDNT_SAY`."""
    named = in_round(given)
    read = next(
        (
            READS[call]
            for call in READS
            for name in named[call]
            if stuck_on in (try_name(name, number) for number in range(1, TRIES + 1))
        ),
        None,
    )
    called = _here(given, Called, stuck_on)
    replied = _here(given, Replied, stuck_on)
    if read is None or called is None or replied is None:
        return COULDNT_SAY
    try:
        line = read(called.call.ask, replied)
    except (ValueError, CouldntCheck):
        # Not swallowed: an ask or a reply the record can't read is couldn't say, stated.
        return COULDNT_SAY
    return COULDNT_SAY if line is None else line


def _here[T: (Called, Replied)](given: Given, kind: type[T], name: str) -> T | None:
    """The `kind` entry of the given stage and round named `name`."""
    return next(
        (
            entry
            for entry in given.entries
            if isinstance(entry, kind)
            and (entry.stage, entry.round, entry.name) == (given.stage, given.round, name)
        ),
        None,
    )
