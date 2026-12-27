"""The two files that pass between onboarding and the landlord's command that moves an app
(`docs/operations/take-over.md`), each one JSON object. No area imports the landlord's code, so both
shapes are stated here too, and a test holds that the landlord's own reader and writer fit them.

- What the client approved, which the move reads: `approval_of` gives it from the onboarding they
  approved. It has the client; `list_fingerprint` and `proposal_fingerprint`; and `app` and each of
  `databases`, by the landlord's `name` for it and its `uuid` at the hosting.
- What the landlord printed of the move, which a person gives to `sds-onboard`: the same, with the
  move's `state`, and `printed_at`, a time with its zone. `moved_from` checks its shape, and
  `why_not_moved` that it shows the approved takeover as done, and is new enough to go by: an app
  can be put back at any time, and only the landlord knows (rule 30).

No refusal repeats a value.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.identity_and_secrets.landlord_replies import is_a_name, zoned_time
from sds.identity_and_secrets.values import Fingerprint
from sds.members_and_directives.onboarding_file import OnboardingFileError
from sds.record.fields import FieldError, Fields
from sds.record.onboarding_entries import OnboardingProposed
from sds.record.onboarding_in_force import Taken, taken_over_by

MOVED: Final = "moved"
GOOD_FOR: Final = timedelta(hours=1)


@dataclass(frozen=True, kw_only=True)
class Shown:
    """The move of one app, as the landlord printed it."""

    client: str
    state: str
    list_fingerprint: Fingerprint
    proposal_fingerprint: Fingerprint
    app: Taken
    databases: tuple[Taken, ...]
    printed_at: datetime


def approval_of(agreed: OnboardingProposed) -> str:
    """What the landlord's move reads, for `agreed`, a takeover the client approved."""
    if agreed.take_over is None:
        raise ValueError("only an onboarding that takes over an app is approved for a move")
    app, *databases = [{"name": e.name, "uuid": e.uuid} for e in taken_over_by(agreed)]
    return compact_text(
        {
            "client": agreed.member.client,
            "list_fingerprint": agreed.take_over.list_fingerprint.sha256,
            "proposal_fingerprint": agreed.fingerprint.sha256,
            "app": app,
            "databases": databases,
        }
    )


def moved_from(text: str) -> Shown:
    """What the landlord printed, from the file's text."""
    given = object_from(text)
    if given is None:
        raise _refused("it isn't one JSON object that names each key once")
    try:
        held = Fields(given)
        shown = Shown(
            client=held.text("client"),
            state=held.text("state"),
            list_fingerprint=_fingerprint(held, "list_fingerprint"),
            proposal_fingerprint=_fingerprint(held, "proposal_fingerprint"),
            app=_taken(held.anything("app")),
            databases=held.each("databases", _taken),
            printed_at=_time(held, "printed_at"),
        )
        held.end()
    except FieldError as error:
        # Not swallowed: refused with the reader's own words, which never repeat a value.
        raise _refused(str(error)) from None
    return shown


def why_not_moved(shown: Shown, agreed: OnboardingProposed, now: datetime) -> str | None:
    """Each reason `shown` doesn't show at `now` that the app of `agreed`, the takeover the client
    approved, has moved; None when it does."""
    if agreed.take_over is None:
        return "the client approved no takeover"
    app, *databases = taken_over_by(agreed)
    checks = (
        (shown.client == agreed.member.client, "it's another client's"),
        (shown.state == MOVED, "it doesn't say the app is moved"),
        (
            shown.list_fingerprint == agreed.take_over.list_fingerprint,
            "its list's fingerprint isn't the one the client approved",
        ),
        (
            shown.proposal_fingerprint == agreed.fingerprint,
            "its onboarding's fingerprint isn't the one the client approved",
        ),
        (shown.app == app, "its app isn't the one the client approved, by name and id"),
        (
            sorted(shown.databases) == sorted(databases),
            "its databases aren't the ones the client approved, by name and id",
        ),
        (shown.printed_at <= now, "it's printed after this run began"),
        (now - shown.printed_at <= GOOD_FOR, "it's printed more than an hour ago: print it again"),
    )
    return "; ".join(why for is_so, why in checks if not is_so) or None


def _fingerprint(held: Fields, name: str) -> Fingerprint:
    given = held.text(name)
    try:
        return Fingerprint(given)
    except ValueError:
        # Not swallowed: refused, naming the field.
        raise FieldError(f"its {name} isn't a SHA-256 in lowercase hex") from None


def _time(held: Fields, name: str) -> datetime:
    time = zoned_time(held.text(name))
    if time is None:
        raise FieldError(f"its {name} isn't a time with its zone")
    return time


def _taken(value: object) -> Taken:
    held = Fields(value)
    name, uuid = held.text("name"), held.text("uuid")
    held.end()
    if not is_a_name(name) or not is_a_name(uuid):
        raise FieldError("a name or a uuid isn't a lowercase name")
    return Taken(name, uuid)


def _refused(why: str) -> OnboardingFileError:
    return OnboardingFileError(f"the file of the app's move is refused: {why}")
