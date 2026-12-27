"""Says where a client's onboarding stands for one of its members, step by step, and what comes
next. Run it on the server, as root, from the root of this repository, as `kit.py --check` is:

    .venv/bin/python deploy/server/onboarding_status.py <settings file> --member <name>

`docs/operations/onboard-a-client.md` is the checklist it follows. It changes nothing, so running it
again is safe. No single part sees all of the state, so it joins three:

- the server: what `kit.py --check` checks, the secrets the settings name, and the login service's
  published keys;
- the instance, whose `sds-show-onboarding` says what its settings, the Warden's stop, and the
  record show (`sds.instance.onboarding_steps`);
- the landlord, which says how far the app's move is (`move_app show`), and gives the restores and
  a takeover's proofs it keeps (`kept_restores`).

A part that can't be reached makes what rests on it couldn't check, never not done, and the others
are still read.

Each line it prints is one JSON object (Code Brain 3): one for each step, with who does it, whether
it's done, not done, or couldn't be checked, or needs nothing, and why; then the first step in order
that isn't done or couldn't be checked, who does it, and the page to read. It exits 0 when every
step is done or needs nothing, 1 when one isn't done, and 3 when none is known undone and one
couldn't be checked. No line holds a secret or a secret's ID (rule 23).
"""

import argparse
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final
from urllib.parse import urlsplit

from kit import PASS_WAIT, on_the_server, results_of, the_servers_kit
from kit_lock import LOCK
from kit_networks import standing_landlord
from kit_record import SETTINGS_FILE
from kit_run import ANSWERS, EXEC_CAP, EXEC_LIMIT, EXIT_CODES, PYTHON, Kit, StopRun, say
from kit_secrets import secret_homes
from kit_settings import KitSettings

from sds.checks.json_object import object_from
from sds.checks.result import Answer
from sds.identity_and_secrets.https_sender import https_sender
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.private_hosts import Private
from sds.identity_and_secrets.published_keys import KeysUnreadError, PublishedKeys
from sds.instance.onboarding_steps import Part, Shown, Stand, Stands, Taking, shown_from
from sds.landlord.vendors import VendorFailed
from sds.members_and_directives.onboarding_file import OnboardingFileError
from sds.members_and_directives.take_over_move import MOVED, moved_from

SHOW: Final = "/app/.venv/bin/sds-show-onboarding"
MOVE_APP: Final = "sds.landlord.move_app"
KEPT_RESTORES: Final = "sds.landlord.kept_restores"
# Seconds: the instance reads every work the record holds.
SHOW_LIMIT: Final = 300.0
# The most bytes read of what a part says: its last ones.
SAID_CAP: Final = 1024 * 1024
WARDEN, CLIENT, SDS = "the Warden", "the client", "SDS"
PAGES: Final = "docs/operations"
NOT_LOOKED_AT: Final = (
    "whether each account exists wasn't checked: this goes only by whether the secrets the settings"
    " name can be read, and whether the login service's keys answer"
)
# From the worst: a step stands as its worst part does.
WORST_FIRST: Final = (Stands.NOT_DONE, Stands.COULDNT_CHECK, Stands.DONE, Stands.NOTHING_NEEDED)
DONE: Final = Stand(Stands.DONE)


@dataclass(frozen=True)
class Step:
    """One step of the checklist: who does it, where it stands, and the page that says how."""

    name: str
    who: str
    stand: Stand
    page: str


class NotSaid(Exception):
    """A part didn't say what it was asked. The message says why, and holds no secret."""


def fetch_the_keys(settings: KitSettings) -> None:
    """Raises `KeysUnreadError` unless the login service's published keys can be used."""
    address = urlsplit(settings.instance["login_service_published_keys"])
    outbound = Outbound(https_sender(), sleep=time.sleep)
    # No key has this id, so all that's learned is whether the keys can be used.
    PublishedKeys(address.netloc, address.path, outbound).key("")


def status(kit: Kit, member: str, keys: Callable[[KitSettings], None]) -> int:
    """Says where each step stands and what comes next; the exit code."""
    steps = steps_of(kit, member, keys)
    for number, each in enumerate(steps, start=1):
        stand = each.stand
        say(step=each.name, number=number, who=each.who, answer=stand.stands.value, why=stand.why)
    left = [each for each in steps if each.stand.stands in (Stands.NOT_DONE, Stands.COULDNT_CHECK)]
    if not left:
        say(next="nothing", answer=Stands.DONE.value)
        return EXIT_CODES[Answer.PASSED]
    first = left[0]
    say(next=first.name, answer=first.stand.stands.value, who=first.who, read=first.page)
    is_undone = any(each.stand.stands is Stands.NOT_DONE for each in left)
    return EXIT_CODES[Answer.FAILED if is_undone else Answer.COULDNT_CHECK]


def steps_of(kit: Kit, member: str, keys: Callable[[KitSettings], None]) -> list[Step]:
    """The eight steps, in the checklist's order."""
    shown = _shown(kit, member)
    parts, landlord = shown.parts, _landlord(kit)
    taken = shown.taking is not None
    moved = [_moved(kit, landlord, shown.client, shown.taking)] if shown.taking else []
    backup = parts[Part.BACKUP]
    is_backed_up = backup.stands is not Stands.NOT_DONE
    return [
        Step(
            "the client's accounts and access",
            f"{WARDEN}, with the client",
            _accounts(kit, keys),
            f"{PAGES}/server-run.md#what-a-person-does",
        ),
        Step(
            "the instance",
            WARDEN,
            _joined([*_servers(kit), parts[Part.INSTANCE]]),
            f"{PAGES}/server-run.md#running-it",
        ),
        Step("the readiness report", WARDEN, parts[Part.REPORT], f"{PAGES}/onboarding.md"),
        Step(
            "what the app must add",
            CLIENT,
            parts[Part.ADDITIONS],
            f"{PAGES}/onboarding-readiness.md#read-its-answer",
        ),
        Step("the client's approval", CLIENT, parts[Part.APPROVAL], f"{PAGES}/onboarding.md"),
        Step(
            "the takeover" if taken else "the takeover or the create",
            WARDEN,
            _joined([*moved, parts[Part.ONBOARDED]]),
            f"{PAGES}/take-over.md#moving-the-app"
            if taken
            else f"{PAGES}/onboarding.md#an-app-onboarding-creates",
        ),
        Step(
            "the first backup and a restore of it",
            WARDEN if is_backed_up else SDS,
            _joined([backup, *_restores(kit, landlord, shown)]),
            f"{PAGES}/restore.md#proving-a-members-backup"
            if is_backed_up
            else f"{PAGES}/landlord-backups.md#checking-it",
        ),
        Step(
            "the first update",
            SDS,
            parts[Part.UPDATE],
            f"{PAGES}/onboard-a-client.md#8-the-first-update",
        ),
    ]


def _joined(stands: Sequence[Stand]) -> Stand:
    """Where a step stands by its parts: as the worst of them, for each of that one's reasons."""
    worst = next(each for each in WORST_FIRST if any(one.stands is each for one in stands))
    whys = (one.why for one in stands if one.stands is worst and one.why)
    return Stand(worst, "; ".join(dict.fromkeys(whys)))


def _couldnt_check(why: str) -> Stand:
    return Stand(Stands.COULDNT_CHECK, why)


def _accounts(kit: Kit, keys: Callable[[KitSettings], None]) -> Stand:
    """Judged by what the accounts give, since nothing here can look at one."""
    found = []
    try:
        kit.read_secrets(kit.settings, secret_homes(kit.settings))
    except StopRun as stop:
        # Not swallowed: not done when a person has something to do, or else couldn't check.
        is_undone = stop.person or stop.answer is Answer.FAILED
        why = "; ".join(each for each in (stop.reason, stop.person) if each)
        found.append(Stand(Stands.NOT_DONE if is_undone else Stands.COULDNT_CHECK, why))
    try:
        keys(kit.settings)
    except KeysUnreadError as error:
        # Not swallowed: couldn't check, with its fixed reason.
        found.append(_couldnt_check(f"the login service: {error}"))
    stand = _joined(found or [DONE])
    return Stand(stand.stands, "; ".join(each for each in (stand.why, NOT_LOOKED_AT) if each))


def _servers(kit: Kit) -> list[Stand]:
    """What `kit.py --check` checks, and whether the instance answers that it's ready."""
    stands = {
        Answer.PASSED: Stands.DONE,
        Answer.FAILED: Stands.NOT_DONE,
        Answer.COULDNT_CHECK: Stands.COULDNT_CHECK,
    }
    found = [
        Stand(stands[each.answer], f"{each.check}: {each.reason}" if each.reason else "")
        for each in results_of(kit)
    ]
    address = f"http://127.0.0.1:{Private.INSTANCE.port}/health/ready"
    try:
        asked = (PYTHON, "-c", ANSWERS, address)
        ran = kit.server.execute(kit.names.instance, asked, "/", EXEC_LIMIT, EXEC_CAP)
    except VendorFailed as error:
        # Not swallowed: couldn't check, with Docker's reason.
        return [*found, _couldnt_check(f"the instance: {error}")]
    if ran.exit_code != 0:
        found.append(_couldnt_check("the instance doesn't answer that it's ready"))
    return found


def _shown(kit: Kit, member: str) -> Shown:
    """What the instance says, or each of its parts couldn't check when it can't be asked."""
    client = kit.settings.name
    command = (SHOW, "--settings", SETTINGS_FILE, "--member", member)
    try:
        code, lines = _said(kit, kit.names.instance, command, SHOW_LIMIT)
        if code != 0:
            raise NotSaid(f"its command exited {code}")
        shown = shown_from(lines[-1] if lines else "", client, member)
        if shown is None:
            raise NotSaid("what its command printed isn't of the contract")
    except NotSaid as error:
        # Not swallowed: each part that rests on the instance is couldn't check.
        why = f"the instance couldn't be asked: {error}"
        return Shown(client, member, {part: _couldnt_check(why) for part in Part})
    return shown


def _said(
    kit: Kit, container: str, command: tuple[str, ...], limit: float = EXEC_LIMIT
) -> tuple[int, list[str]]:
    """A command's exit code in the container, and the lines it printed."""
    try:
        ran = kit.server.execute(container, command, "/", limit, SAID_CAP)
    except VendorFailed as error:
        raise NotSaid(str(error)) from None
    return ran.exit_code, ran.output.decode(errors="replace").splitlines()


def _landlord(kit: Kit) -> str | Stand:
    """The landlord's container, or why it can't be asked."""
    try:
        return standing_landlord(kit.server, kit.settings)
    except (StopRun, VendorFailed) as error:
        # Not swallowed: what rests on the landlord is couldn't check, with the reason.
        return _couldnt_check(f"the landlord couldn't be asked: {error}")


def _moved(kit: Kit, landlord: str | Stand, client: str, taking: Taking) -> Stand:
    """Whether the landlord says it moved the app the client approved taking over."""
    if isinstance(landlord, Stand):
        return landlord
    command = (PYTHON, "-m", MOVE_APP, "show", "--client", client, "--app", taking.app)
    try:
        code, lines = _said(kit, landlord, command)
        ended = object_from(lines[-1]) if lines else None
        # Python itself exits 1 too, so a refusal is the command's own only when it says so.
        if code == 1 and ended is not None and ended.get("answer") == Answer.FAILED.value:
            return Stand(Stands.NOT_DONE, "the landlord has no move of the app: move it")
        if code != 0:
            raise NotSaid(f"its command exited {code}")
        shown = moved_from(_line_with("state", lines))
    except (NotSaid, OnboardingFileError) as error:
        # Not swallowed: couldn't check, with a reason that repeats no value.
        return _couldnt_check(f"the landlord couldn't say how far the move is: {error}")
    if (shown.client, shown.app.uuid) != (client, taking.app):
        return _couldnt_check("the landlord gave another app's move")
    if shown.proposal_fingerprint.sha256 != taking.proposal:
        why = "the landlord's move of the app is for another approval than the client's last"
        return Stand(Stands.NOT_DONE, why)
    if shown.state != MOVED:
        return Stand(Stands.NOT_DONE, f"the app's move is {shown.state}, not {MOVED}")
    return DONE


def _restores(kit: Kit, landlord: str | Stand, shown: Shown) -> list[Stand]:
    """Whether a backup of each of the member's databases was restored, for those SDS backs up. A
    takeover's proof is such a restore."""
    if not shown.databases:
        return []
    if isinstance(landlord, Stand):
        return [landlord]
    app = () if shown.taking is None else ("--app", shown.taking.app)
    command = (PYTHON, "-m", KEPT_RESTORES, "--client", shown.client, *app)
    try:
        code, lines = _said(kit, landlord, command)
        if code != 0:
            raise NotSaid(f"its command exited {code}")
        restored, damaged = _restored(_line_with("restores", lines), shown)
    except NotSaid as error:
        # Not swallowed: couldn't check, with a reason that repeats no value.
        return [_couldnt_check(f"the landlord couldn't say what was restored: {error}")]
    found = []
    for each in shown.databases:
        if each in restored:
            found.append(DONE)
        elif each in damaged:
            found.append(_couldnt_check(f"the landlord's note of {each}'s restore can't be read"))
        else:
            found.append(Stand(Stands.NOT_DONE, f"no backup of {each} was restored yet"))
    return found


def _line_with(key: str, lines: Sequence[str]) -> str:
    """The one line that's a JSON object with `key`: a command's own, beside its log lines."""
    found = [each for each in lines if key in (object_from(each) or {})]
    if len(found) != 1:
        raise NotSaid("it didn't print the one line it should")
    return found[0]


def _restored(line: str, shown: Shown) -> tuple[set[str], set[str]]:
    """The databases with a good restore, a takeover's proofs among them, and those whose note is
    damaged, by the landlord's names. Read whole, or not at all (rule 30)."""
    given: Mapping[str, Any] = object_from(line) or {}
    if set(given) != {"client", "restores", "damaged", "proofs"}:
        raise NotSaid("what it printed isn't of its shape")
    if given["client"] != shown.client:
        raise NotSaid("it gave another client's")
    restored = {_text(each, "database") for each in _list(given["restores"])}
    damaged = {_text({"name": each}, "name") for each in _list(given["damaged"])}
    proven = {
        _text(each, "database")
        for each in _list(given["proofs"])
        if _text(each, "answer") == Answer.PASSED.value
    }
    uuids = {} if shown.taking is None else shown.taking.databases
    return restored | {name for name, uuid in uuids.items() if uuid in proven}, damaged


def _list(given: object) -> list[Any]:
    if not isinstance(given, list):
        raise NotSaid("what it printed isn't of its shape")
    return given


def _text(given: object, key: str) -> str:
    found = given.get(key) if isinstance(given, dict) else None
    if not isinstance(found, str):
        raise NotSaid("what it printed isn't of its shape")
    return found


def main(
    argv: Sequence[str],
    kit_for: Callable[[KitSettings], Kit] = the_servers_kit,
    user: Callable[[], int] = os.geteuid,
    lock: Path = LOCK,
    wait: float = PASS_WAIT,
    keys: Callable[[KitSettings], None] = fetch_the_keys,
) -> int:
    parser = argparse.ArgumentParser(
        prog="onboarding_status.py", description="Say where a client's onboarding stands."
    )
    parser.add_argument("settings", type=Path, help="this server's settings file")
    parser.add_argument("--member", required=True, help="the client's member, by its name")
    given = parser.parse_args(argv)

    def act(kit: Kit) -> int:
        return status(kit, given.member, keys)

    return on_the_server(given.settings, act, kit_for, user, lock, wait)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
