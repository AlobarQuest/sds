"""What each kind of entry in a work's record says, as a plain sentence: what happened, and who did
it (rule 11). The words are chosen when a page is shown and never stored, so an older entry reads as
a new one does.

`sentence` takes an entry's row, as the instance's read gives it, and a `Voice`, which names the
client as the reader knows them: "you" on the client's pages. `SENTENCES` has a function for each
kind, by its name in the record. Those kinds live in areas Change Manager doesn't load, so they're
held here by name, and a test holds the names to the record's. A kind that isn't there, or a row
without what its sentence needs, gets a plain fallback, never the kind's name.

A sentence never holds a fingerprint, a commit, a call's name, or a reply: the page shows those in
the entry's technical detail. It never says that something went well where the record doesn't: a
reply's sentence says only who answered.

`STAGE_TEXT` says what happens at each stage. `FACT_TEXT` says a fact a stage's line gives, by its
name and value, in place of the stage's own sentence.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Final

from sds.change_manager.page_text import THE_CLIENTS_INSTANCE, WARDENS_THE_INSTANCE
from sds.members_and_directives.kinds_of_change import (
    BACKUP,
    RESTART,
    ROTATION,
    SECURITY_PATCH,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)

type Row = Mapping[str, object]


@dataclass(frozen=True)
class Voice:
    """How a page names the client: as a sentence's subject, as its object, and as an owner; and
    what it calls the client's instance, which its own work names in place of a member."""

    subject: str
    object: str
    owner: str
    instance: str


TO_THE_CLIENT: Final = Voice("You", "you", "your", THE_CLIENTS_INSTANCE)
TO_THE_WARDEN: Final = Voice("The client", "the client", "the client's", WARDENS_THE_INSTANCE)

# Each stage, by its name in the record, with what happens there.
STAGE_TEXT: Final = MappingProxyType(
    {
        "Intake": "Intake, where SDS takes work in",
        "Propose": "Propose, where SDS writes down what exactly would change",
        "Decide": "Decide, where the change is approved or refused",
        "Make": "Make, where SDS makes the change without putting it live",
        "Verify": "Verify, where SDS checks the change before it goes live",
        "Release": "Release, where the change goes live",
        "Watch and report": (
            "Watch and report, where SDS watches that the app still works after the change"
        ),
    }
)
DECIDE: Final = "Decide"
UNKNOWN_STAGE: Final = "a stage this page has no words for"

# Each kind of change, by its name in the record: what the member needs.
KIND_TEXT: Final = MappingProxyType(
    {
        WITHIN_ITS_MAJOR_VERSION.name: ("an update of a dependency within its major version"),
        TO_A_NEW_MAJOR_VERSION.name: ("an update of a dependency to a new major version"),
        SECURITY_PATCH.name: "a patch for a security problem",
        ROTATION.name: "a new value for one of SDS's own secrets",
        RESTART.name: "a restart of its app, which is down",
        BACKUP.name: "a backup of its databases",
    }
)

MODULE_TEXT: Final = MappingProxyType(
    {
        "github": "its GitHub module, which works with the app's code,",
        "health": "its health module, which checks that the app answers,",
        "running-commit": "its module that reads which version the app runs",
        "secret-store": "its secret store module, which has the access to run the app,",
        "toolchain": "its toolchain module, which works with the app's dependencies,",
        "Make's model loop": "its module that has an AI model write the change",
    }
)
ANOTHER_MODULE: Final = "one of its modules"

_DONE: Final = MappingProxyType(
    {
        "Intake": "SDS took the work in.",
        "Propose": "The proposal is written.",
        "Decide": "The change is approved. The technical detail holds what approved it.",
        "Make": "SDS finished Make. Nothing is live yet.",
        "Verify": "The change passed SDS's checks.",
        "Release": (
            "SDS finished Release. The technical detail says what it did, and whether anything went"
            " live."
        ),
        "Watch and report": "SDS finished Watch and report, the last stage.",
    }
)
_FAILED: Final = MappingProxyType(
    {
        "Make": "SDS couldn't make the change.",
        "Verify": "The change didn't pass SDS's checks, so it didn't go live.",
        "Release": "The release didn't go through.",
    }
)
# `{subject}`, `{object}`, and `{owner}` are the voice's.
FACT_TEXT: Final = MappingProxyType(
    {
        ("approved by", "the client"): "{subject} approved the change, so SDS can make it.",
        ("approved by", "a directive"): (
            "One of {owner} directives, a decision made ahead of time, approved the change."
        ),
        ("approved by", "a house rule"): (
            "A house rule, App Wardens' decision in advance for every member, approved the change."
        ),
        ("why Intake ends the work", "SDS doesn't take change requests yet"): (
            "SDS doesn't take change requests yet, so the work ends and nothing was changed."
        ),
        ("why Propose ends the work", "the client's version limit stops it"): (
            "{owner} version limit stops this update, so the work ends and nothing was changed."
        ),
        ("why Propose ends the work", "the update is held"): (
            "This update is held, because the app failed its health check after an earlier try."
            " The work ends and nothing was changed."
        ),
        ("why Propose ends the work", "SDS doesn't take change requests yet"): (
            "SDS doesn't take change requests yet, so the work ends and nothing was changed."
        ),
        ("the client is told", "the patch is past the client's version limit"): (
            "The proposal is written. This security patch goes past {owner} version limit, which"
            " doesn't stop one."
        ),
        ("the client is told", "the secret is exposed, and it's rotated at once"): (
            "The proposal is written. The secret is exposed, so SDS gives it a new value at once."
        ),
        ("why Make ends the work", "the dependency was already at the approved version"): (
            "The app already used the approved version, so nothing had to change."
        ),
        ("why Make ends the work", "SDS doesn't take change requests yet"): (
            "SDS doesn't take change requests yet, so the work ends and nothing was changed."
        ),
        ("why the work ends", "the proposal is out of date"): (
            "The app changed after the proposal was written, so the proposal is out of date and the"
            " work ends."
        ),
        ("rebuilt change", "the same as the accepted round's"): (
            "The change passed SDS's checks, and it's the same as the one {object} accepted before."
        ),
        ("rebuilt change", "different from the accepted round's"): (
            "The change passed SDS's checks, and it's different from the one {object} accepted"
            " before."
        ),
        ("rebuilt change", "couldn't be compared"): (
            "The change passed SDS's checks, but SDS couldn't check whether it's the same as the"
            " one {object} accepted before."
        ),
        ("why Release failed", "the default branch moved"): (
            "The app's code changed while SDS was working, so this release didn't go through."
        ),
        (
            "why Release failed",
            "a check after the switch didn't pass, and the old value is back",
        ): "The new value didn't pass a check, so SDS put the old one back.",
    }
)

_WHY_ROTATE: Final = MappingProxyType(
    {
        "the secret is exposed": "it's exposed, so someone else may know it",
        "the secret is past its rotation age": "it's old enough to be replaced",
        "the Warden asked for it": "App Wardens asked for it",
    }
)
_CASES: Final = MappingProxyType(
    {
        "too big": "is too big for one piece of work",
        "too vague": "is too vague to act on",
        "not offered": "asks for something SDS doesn't offer",
    }
)
_LAUNCH_LEFT: Final = MappingProxyType(
    {
        "refused": "couldn't be removed",
        "couldn't check": "may still be there, since SDS couldn't check that it was removed",
    }
)

NO_WORDS: Final = "{who} added something to the record that this page has no words for."
SOMEONE: Final = "Someone"


class _NoWordsError(Exception):
    """The row doesn't hold what its kind's sentence needs."""


def sentence(row: Row, voice: Voice) -> str:
    """What the entry says, as text that isn't escaped yet."""
    say = SENTENCES.get(str(row.get("kind")))
    if say is not None:
        try:
            return say(row, voice)
        except _NoWordsError:
            # Not swallowed: the page says it has no words for the entry, and shows all it holds.
            pass
    return NO_WORDS.format(who=_who(row, voice))


def news(rows: Sequence[Row]) -> Row | None:
    """The latest entry that says something of its own. A move to a stage, and a stage that needed
    nothing and gave no reason, say nothing new: after a refusal, they'd hide that the client
    refused. Decide's line that nothing was approved is news unless what came before it says why the
    work ended."""
    latest: Row | None = None
    for row in rows:
        if not _says_nothing_new(row) or (
            row.get("kind") == "StageLine"
            and row.get("stage") == DECIDE
            and not _says_why_it_ended(latest)
        ):
            latest = row
    return latest


def _says_why_it_ended(row: Row | None) -> bool:
    if row is None:
        return False
    body = row.get("body")
    return row.get("kind") in {"Answered", "Expired", "Cancelled", "Closed"} or (
        isinstance(body, Mapping) and body.get("outcome") == "nothing was needed"
    )


def _says_nothing_new(row: Row) -> bool:
    body = row.get("body")
    if row.get("kind") != "StageLine" or not isinstance(body, Mapping):
        return row.get("kind") == "Moved"
    return body.get("outcome") == "nothing was needed" and not body.get("facts")


def moment(row: Row) -> str | None:
    """When the entry was added, in UTC, in words; None for a row that doesn't say."""
    given = row.get("at")
    if type(given) is not str:
        return None
    try:
        at = datetime.fromisoformat(given).astimezone(UTC)
    except (ValueError, OverflowError):
        # Not swallowed: the page shows no time in words, and the row's own text as it is.
        return None
    return f"{at.day} {at:%B %Y, %H:%M} UTC"


def _who(row: Row, voice: Voice) -> str:
    """Who acted, by the kind of actor the record names. An instance and a module are both SDS; the
    technical detail names which."""
    known = {
        "a person at the client": voice.subject,
        "the Warden": "The Warden",
        "an instance": "SDS",
        "a module": "SDS",
        "a model": "An AI model",
    }
    return known.get(str(row.get("by_kind")), SOMEONE)


def _held(row: Row, name: str) -> object:
    body = row.get("body")
    if not isinstance(body, Mapping) or name not in body:
        raise _NoWordsError
    return body[name]


def _text(row: Row, name: str) -> str:
    value = _held(row, name)
    if type(value) is not str:
        raise _NoWordsError
    return value


def _number(row: Row) -> str:
    """The number an entry's name is."""
    name = row.get("name")
    if type(name) is not str or not name.isdecimal():
        raise _NoWordsError
    return name


def _one_of(texts: Mapping[str, str], value: str) -> str:
    if value not in texts:
        raise _NoWordsError
    return texts[value]


def _stage(row: Row) -> str:
    """The stage's own name, which the glossary gives."""
    stage = str(row.get("stage"))
    return stage if stage in STAGE_TEXT else UNKNOWN_STAGE


def _with_reason(said: str, reason: object, owner: str) -> str:
    """`said`, and the reason the client gave, in their own words, when they gave one."""
    if type(reason) is not str:
        return said
    return f"{said} {owner[0].upper()}{owner[1:]} reason: “{reason.strip()}”"


def _requested(row: Row, voice: Voice) -> str:
    return f"{_who(row, voice)} asked for this work: “{_text(row, 'text').strip()}”"


def _happened(row: Row, voice: Voice) -> str:
    kind = _text(row, "kind")
    return f"SDS found that {_text(row, 'member')} needs {KIND_TEXT.get(kind, kind)}."


def _secret_to_rotate(row: Row, voice: Voice) -> str:
    why = _one_of(_WHY_ROTATE, _text(row, "why"))
    return (
        f"{_who(row, voice)} started work to give SDS's own secret {_text(row, 'secret')} a new"
        f" value, because {why}."
    )


def _exposed(row: Row, voice: Voice) -> str:
    return (
        f"{_who(row, voice)} reported that the credential {_text(row, 'secret')} is exposed, so"
        " someone else may know it."
    )


def _told_of_exposure(row: Row, voice: Voice) -> str:
    told = f"{voice.object} and the Warden" if _held(row, "warden") is True else voice.object
    return f"SDS told {told} about the exposed credential. This is time {_number(row)}."


def _marked_rotated(row: Row, voice: Voice) -> str:
    return f"{_who(row, voice)} marked the exposed credential as replaced with a new one."


def _record_backed_up(row: Row, voice: Voice) -> str:
    return "SDS backed up its own record."


def _work_deleted(row: Row, voice: Voice) -> str:
    return f"{_who(row, voice)} deleted a piece of work from the record."


def _moved(row: Row, voice: Voice) -> str:
    return f"SDS moved the work to {STAGE_TEXT.get(str(row.get('stage')), UNKNOWN_STAGE)}."


def _stage_line(row: Row, voice: Voice) -> str:
    facts = _held(row, "facts")
    if not isinstance(facts, list | tuple):
        raise _NoWordsError
    for fact in facts:
        said = FACT_TEXT.get(tuple(fact)) if isinstance(fact, list | tuple) else None
        if said is not None:
            said = said.format(subject=voice.subject, object=voice.object, owner=voice.owner)
            return said[0].upper() + said[1:]
    stage, outcome = _stage(row), _text(row, "outcome")
    if outcome == "done":
        return _DONE.get(stage, f"SDS finished {stage}.")
    if outcome == "failed":
        return _FAILED.get(stage, f"{stage} didn't go through.")
    if outcome == "nothing was needed" and stage == DECIDE:
        return "Nothing was approved, so nothing was changed. The technical detail says why."
    if outcome == "nothing was needed":
        return f"Nothing was needed at {stage}."
    raise _NoWordsError


def _called(row: Row, voice: Voice) -> str:
    call = _held(row, "call")
    if not isinstance(call, Mapping):
        raise _NoWordsError
    kind, stage = call.get("kind"), _stage(row)
    if _held(row, "stands_in_for") is not None:
        return f"SDS asked for a step at {stage} to be done by hand."
    if kind == "ModelCall":
        return f"SDS asked an AI model for help at {stage}."
    if kind == "ModuleCall":
        module = MODULE_TEXT.get(str(call.get("module")), ANOTHER_MODULE)
        return f"SDS asked {module} for a step at {stage}."
    if kind == "PersonCall" and call.get("of") == "the Warden":
        return f"SDS asked the Warden for an answer at {stage}."
    if kind == "PersonCall":
        return f"SDS asked {voice.object} for an answer at {stage}."
    raise _NoWordsError


def _replied(row: Row, voice: Voice) -> str:
    """Never what was answered: a reply may refuse, fail, or say it couldn't check."""
    if row.get("by_kind") == "a module":
        module = MODULE_TEXT.get(str(row.get("by_name")), ANOTHER_MODULE)
        who = f"SDS got an answer from {module.rstrip(',')}"
    else:
        who = f"{_who(row, voice)} answered SDS"
    return f"{who}. The technical detail holds the answer."


def _draft_tried(row: Row, voice: Voice) -> str:
    if _held(row, "reason") is None:
        return f"An AI model drafted the proposal, on try number {_number(row)}."
    return f"SDS couldn't use an AI model's draft of the proposal, on try number {_number(row)}."


def _model_send_started(row: Row, voice: Voice) -> str:
    return "SDS started to send a message to an AI model."


def _model_sent(row: Row, voice: Voice) -> str:
    return "SDS finished sending a message to an AI model, and noted what it cost."


def _broken_down(row: Row, voice: Voice) -> str:
    tasks = _held(row, "tasks")
    if not isinstance(tasks, list | tuple):
        raise _NoWordsError
    split = "one task" if len(tasks) == 1 else f"{len(tasks)} tasks"
    return f"{_who(row, voice)} split proposal version {_number(row)} into {split}."


def _proposed(row: Row, voice: Voice) -> str:
    return f"{_who(row, voice)} wrote proposal version {_number(row)}."


def _answered(row: Row, voice: Voice) -> str:
    did = _one_of({"approve": "approved", "refuse": "refused"}, _text(row, "answer"))
    said = f"{_who(row, voice)} {did} proposal version {_number(row)}."
    return _with_reason(said, _held(row, "reason"), voice.owner)


def _reminded(row: Row, voice: Voice) -> str:
    return (
        f"SDS noted a reminder that proposal version {_number(row)} waits for {voice.owner} answer."
    )


def _expired(row: Row, voice: Voice) -> str:
    return (
        f"Proposal version {_number(row)} wasn't answered in time, so SDS ended the work. Nothing"
        " was changed."
    )


def _made(row: Row, voice: Voice) -> str:
    return "SDS made the change. It isn't live yet."


def _accepted(row: Row, voice: Voice) -> str:
    return f"{_who(row, voice)} accepted the result, so SDS can put it live."


def _not_accepted(row: Row, voice: Voice) -> str:
    said = f"{_who(row, voice)} didn't accept the result, so the work ends."
    return _with_reason(said, _held(row, "reason"), voice.owner)


def _accepted_by_check(row: Row, voice: Voice) -> str:
    return "SDS's own check accepted the result, since the change was approved in advance."


def _accepted_as_the_same_change(row: Row, voice: Voice) -> str:
    round = _held(row, "matched_round")
    if type(round) is not int:
        raise _NoWordsError
    return (
        "SDS made the change again, and its own check accepted it as the same change"
        f" {voice.object} accepted in round {round}."
    )


def _came_to_the_warden(row: Row, voice: Voice) -> str:
    case = _one_of(_CASES, _text(row, "case"))
    return f"{_who(row, voice)} found that the request {case}, so it went to the Warden."


def _with_account(said: str, row: Row) -> str:
    """`said`, and where to read what was done by then, when the entry holds an account of it."""
    body = row.get("body")
    if not isinstance(body, Mapping) or "account" not in body:
        return said
    return f"{said} The technical detail says what SDS had done by then."


def _cancelled(row: Row, voice: Voice) -> str:
    return _with_account(f"{_who(row, voice)} cancelled the work.", row)


def _closed(row: Row, voice: Voice) -> str:
    """A close with a name is the Warden's second, which ends the work where it stands."""
    if row.get("name") == "":
        return _with_account(f"{_who(row, voice)} closed the work.", row)
    return _with_account(
        f"{_who(row, voice)} closed the work for good, so SDS does no more for it.", row
    )


def _stopped(row: Row, voice: Voice) -> str:
    return (
        f"SDS stopped the work at {_stage(row)}, because something went wrong, and raised it to"
        " the Warden."
    )


def _stuck(row: Row, voice: Voice) -> str:
    return (
        f"The work is stuck at {_stage(row)}, because a step didn't go through. SDS raised it to"
        " the Warden."
    )


def _retried(row: Row, voice: Voice) -> str:
    return f"{_who(row, voice)} told SDS to go on with the work at {_stage(row)}."


def _launch_left(row: Row, voice: Voice) -> str:
    why = _one_of(_LAUNCH_LEFT, _text(row, "why"))
    return (
        f"The temporary space where SDS made the change {why}. It's removed when its time runs out."
    )


def _was_held(row: Row, voice: Voice) -> str:
    """A hold that names a commit put the app back; one that names none rolled nothing back."""
    body = row.get("body")
    if isinstance(body, Mapping) and "commit" in body:
        return (
            "The app failed its health check after the release, so SDS put back the version from"
            " before. SDS holds this change: it doesn't try it again until the Warden allows it."
        )
    return (
        "The app failed its health check after the release. SDS couldn't put the version from"
        " before back, because the release changed a setting, so the app still runs this release."
        " The work waits for the Warden."
    )


def _lifted(row: Row, voice: Voice) -> str:
    return f"{_who(row, voice)} lifted the hold on this change."


SENTENCES: Final[Mapping[str, Callable[[Row, Voice], str]]] = MappingProxyType(
    {
        "Requested": _requested,
        "Happened": _happened,
        "SecretToRotate": _secret_to_rotate,
        "Exposed": _exposed,
        "ToldOfExposure": _told_of_exposure,
        "MarkedRotated": _marked_rotated,
        "RecordBackedUp": _record_backed_up,
        "WorkDeleted": _work_deleted,
        "Moved": _moved,
        "StageLine": _stage_line,
        "Called": _called,
        "Replied": _replied,
        "DraftTried": _draft_tried,
        "ModelSendStarted": _model_send_started,
        "ModelSent": _model_sent,
        "BrokenDown": _broken_down,
        "Proposed": _proposed,
        "Answered": _answered,
        "Reminded": _reminded,
        "Expired": _expired,
        "Made": _made,
        "Accepted": _accepted,
        "NotAccepted": _not_accepted,
        "AcceptedByCheck": _accepted_by_check,
        "AcceptedAsTheSameChange": _accepted_as_the_same_change,
        "CameToTheWarden": _came_to_the_warden,
        "Cancelled": _cancelled,
        "Closed": _closed,
        "Stopped": _stopped,
        "Stuck": _stuck,
        "Held": _was_held,
        "Lifted": _lifted,
        "Retried": _retried,
        "LaunchLeft": _launch_left,
    }
)
