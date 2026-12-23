"""When the put-back pass (`put_back.py`) runs: a systemd service and its timer, for root alone,
that the kit installs as it does the firewall's boot service. Their names are fixed, so another run
of the kit leaves one timer. The timer counts from the end of a pass, so two never overlap.

A person's pause is a file here, and so is what the last pass that finished said. `timer_checks`
gives `kit.py --check` the timer, the pause, and that pass, each with one of the three answers."""

import json
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Final

from kit_derived import SETTINGS_FOLDER
from kit_networks import FIRST_SECTION, HERE, SERVICES_FOLDER, systemctl, write_if_other
from kit_run import Kit
from kit_settings import REPOSITORY

from sds.checks.json_object import object_from
from sds.checks.result import Answer, Result
from sds.landlord.replace_file import replace_file
from sds.landlord.vendors import VendorFailed

SERVICE: Final = "sds-put-back.service"
TIMER: Final = "sds-put-back.timer"
# The seconds one pass may take. systemd ends one that goes on for longer still.
PASS_LIMIT: Final = 120
SYSTEMDS_LIMIT: Final = PASS_LIMIT + 30
# Counted from the end of the last pass, so one that takes long is never followed at once.
SINCE_THE_LAST: Final = "OnUnitInactiveSec"
PAUSE: Final = f"{SETTINGS_FOLDER}/put-back.paused"
# There from before the files are written until systemd has taken them.
NOT_TAKEN: Final = f"{SETTINGS_FOLDER}/put-back.timer-due"
LAST: Final = f"{SETTINGS_FOLDER}/put-back.last.json"
RESUME: Final = ".venv/bin/python deploy/server/put_back.py --resume"
PAUSED: Final = (
    "the put-back pass is paused, so a replaced container gets nothing back until a person runs"
    f" `{RESUME}`"
)


def service(settings: Path) -> str:
    command = (REPOSITORY / ".venv/bin/python", HERE / "put_back.py", settings)
    return f"""{FIRST_SECTION}
Description=Put back what a container of SDS's lacks once Coolify has replaced it
After=docker.service

[Service]
Type=oneshot
UMask=0077
TimeoutStartSec={SYSTEMDS_LIMIT}
ExecStart={" ".join(_quoted(str(each)) for each in command)}
"""


def timer(every: int) -> str:
    return f"""{FIRST_SECTION}
Description=Run SDS's put-back pass every {every} seconds

[Timer]
OnActiveSec={every}
{SINCE_THE_LAST}={every}
AccuracySec=5

[Install]
WantedBy=timers.target
"""


def _quoted(text: str) -> str:
    """One word of a systemd command, whatever a path holds."""
    for each, instead in (("\\", "\\\\"), ('"', '\\"'), ("%", "%%"), ("$", "$$")):
        text = text.replace(each, instead)
    return f'"{text}"'


def _files(kit: Kit) -> dict[Path, str]:
    folder = kit.root / SERVICES_FOLDER
    return {
        folder / SERVICE: service(kit.settings.file),
        folder / TIMER: timer(kit.settings.put_back_every),
    }


def put_back_timer(kit: Kit) -> bool:
    """The kit's step: the service and its timer, on and counting."""
    left_over = not write_if_other(kit.root / NOT_TAKEN, "")
    # Each is written, so not `any` over a generator, which stops at the first.
    changed = any([write_if_other(path, text) for path, text in _files(kit).items()]) or left_over
    if changed:
        systemctl(kit, "daemon-reload")
    if not _says_yes(kit, "is-enabled"):
        changed = True
        systemctl(kit, "enable", TIMER)
    if changed or not _says_yes(kit, "is-active"):
        changed = True
        systemctl(kit, "restart", TIMER)
    (kit.root / NOT_TAKEN).unlink()
    return changed


def _says_yes(kit: Kit, asked: str) -> bool:
    return kit.server.run(["systemctl", asked, "--quiet", TIMER]).code == 0


def is_paused(root: Path) -> bool:
    return _there(root / PAUSE)


def _there(path: Path) -> bool:
    """Whether anything is at `path`. A folder that can't be looked in raises `OSError`."""
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def keep_last(root: Path, finished: datetime, answer: Answer, reason: str) -> None:
    """Keeps what the last pass that finished said, for `timer_checks`."""
    said = {"finished": finished.isoformat(), "answer": answer.value, "reason": reason}
    path = root / LAST
    path.parent.mkdir(parents=True, exist_ok=True)
    replace_file(path, json.dumps(said).encode())


def timer_checks(kit: Kit) -> Sequence[Result]:
    return _timer_check(kit), _pause_check(kit), _last_check(kit)


def _timer_check(kit: Kit) -> Result:
    check = "put-back timer"
    try:
        installed = all(_there(p) and p.read_text() == text for p, text in _files(kit).items())
        installed = installed and not _there(kit.root / NOT_TAKEN)
        on = _says_yes(kit, "is-enabled") and _says_yes(kit, "is-active")
    except (OSError, UnicodeDecodeError) as error:
        # Not swallowed: what can't be read is couldn't check, by the error's type.
        return Result(check, Answer.COULDNT_CHECK, f"it couldn't be read: {type(error).__name__}")
    except VendorFailed as error:
        # Not swallowed, as above, with its reason.
        return Result(check, Answer.COULDNT_CHECK, str(error))
    if not installed:
        reason = "it isn't installed as these settings give it: run the kit"
        return Result(check, Answer.FAILED, reason)
    if not on:
        return Result(check, Answer.FAILED, f"{TIMER} is off: run the kit")
    return Result(check, Answer.PASSED)


def _pause_check(kit: Kit) -> Result:
    check = "put-back pause"
    try:
        paused = is_paused(kit.root)
    except OSError as error:
        # Not swallowed: what can't be read is couldn't check.
        return Result(check, Answer.COULDNT_CHECK, f"it couldn't be read: {type(error).__name__}")
    return Result(check, Answer.FAILED, PAUSED) if paused else Result(check, Answer.PASSED)


def _last_check(kit: Kit) -> Result:
    check = "last put-back pass"
    try:
        said = object_from((kit.root / LAST).read_bytes()) or {}
        age = (kit.clock() - datetime.fromisoformat(str(said.get("finished")))).total_seconds()
        answer, reason = Answer(said.get("answer")), str(said.get("reason") or "")
    except FileNotFoundError:
        return Result(check, Answer.COULDNT_CHECK, "none has finished yet")
    except (OSError, ValueError, TypeError) as error:
        # Not swallowed: what can't be read is couldn't check, by the error's type.
        return Result(check, Answer.COULDNT_CHECK, f"it couldn't be read: {type(error).__name__}")
    if age > 2 * kit.settings.put_back_every + SYSTEMDS_LIMIT:
        reason = f"none has finished for {age:.0f} seconds: `journalctl -u {SERVICE}` says why"
        return Result(check, Answer.FAILED, reason)
    if answer is Answer.PASSED:
        return Result(check, Answer.PASSED)
    return Result(check, answer, reason or "it gave no reason")
