"""Release, for a backup of the member's databases (house rule 5; D-143, D-145, D-171; rules 10, 21,
25).

It runs only on SDS's own check's acceptance in this round, after Verify's line (rule 10), and only
for the databases the approved version may touch (`approved_databases`, rule 25); otherwise it
raises by name. It gives back one call a run, each asked until its reply is in this round, through
`sds.release.asking`: for each database in turn, the backup ask, to the secret store module, whose
backup caller makes it (rule 18). Its ask id is made from the work's name outside the record, its id
and its first entry's time, and the database's (`backup_call.ask_id_of`), so an ask made again, by
SDS's tries or the Warden's retry, never dumps a database the landlord already stored (rule 21), and
a work that arrives again under a deleted work's id never reads the old work's backup. The reply,
which the record keeps, holds the backup's time, size, checksum, and key. Backed up goes on to the
next database, and once each is backed up, the done line names them. Refused gives the work out as
stuck, naming the database and the landlord's refusal, so it comes to the Warden (as D-143).

Each reply is read only when the module itself gave it (rule 16), and strictly: one about another
database or ask id is couldn't check, raised by name (rule 30). A backup acted on the work's member
alone; every other answer acted on nothing. Nothing may be deleted. The module's own couldn't check
is asked again up to `this_round.TRIES` tries, then raises `CouldntCheckError`, so the work waits at
Release and is alerted past its limit (as D-145). Every name takes the Warden's retries' suffix
(`this_round.after_retries`).
"""

from typing import Final

from sds.identity_and_secrets import backup_call
from sds.identity_and_secrets.landlord_backup import BackedUp, Backup, BackupAnswer
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.orchestrator.entries import AcceptedByCheck, Happened, Outcome, Replied, StageLine
from sds.orchestrator.place import proposed_here
from sds.orchestrator.says_why import WorkSaysWhyError
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, after_retries, by_the_module
from sds.propose.what_it_may_touch import ItemKind
from sds.release.asking import Ask, ReadReply, asked
from sds.release.calls import CouldntCheckError

WHAT: Final = "the backup"
TRIES_USED: Final = f"the secret store module couldn't check the backup in any of its {TRIES} tries"


class NotReadyError(WorkSaysWhyError):
    """The backup isn't ready for Release in this round. The message names why, in fixed words."""

    def __init__(self, work: str, why: str) -> None:
        super().__init__(work, f"the backup isn't ready for Release: {why}")


def release_a_backup(given: Given, backup: Happened) -> Returned:
    databases = _ready(given)
    for database in databases:
        done = asked(
            given,
            _backup(given, database, backup.member),
            lambda data, database=database: _read(given, data, database, backup.member),
        )
        if isinstance(done, Returned):
            return done
        replied, answer = done
        if answer.answer is Backup.REFUSED:
            refusal = "" if answer.refusal is None else f" ({answer.refusal.value})"
            return Returned(
                Outcome.STUCK,
                f"the landlord refused the backup of the database {database}{refusal}, so the work"
                " is stuck at Release",
                stuck_on=replied.call_name,
            )
    return Returned(Outcome.DONE, f"each database was backed up: {', '.join(databases)}")


def approved_databases(given: Given) -> tuple[str, ...]:
    """The databases the approved version may touch, in its order: what the work names (rule 25).
    None when no version was approved."""
    approved = proposed_here(given.entries, Stage.PROPOSE, 1)
    if approved is None:
        return ()
    items = approved.version.may_touch.items
    return tuple(item for kind, item in items if kind is ItemKind.DATABASE)


def backed_up_in_round(given: Given) -> tuple[BackedUp, ...]:
    """Each approved database's backup, as the module's latest reply at Release in this round that
    backed it up gives it; a database with none is left out."""
    replies = [
        entry
        for entry in given.entries
        if isinstance(entry, Replied)
        and (entry.stage, entry.round) == (Stage.RELEASE, given.round)
        and by_the_module(entry)
        and entry.by.name == SECRET_STORE
    ]
    found = []
    for database in approved_databases(given):
        ask_id = backup_call.ask_id_of(given.work_name(), database)
        answers = (backup_call.read_reply(each.reply.data, database, ask_id) for each in replies)
        backed = [each.backup for each in answers if each.backup is not None]
        if backed:
            found.append(backed[-1])
    return tuple(found)


def _ready(given: Given) -> tuple[str, ...]:
    """The approved databases, once this round holds SDS's acceptance and Verify's line."""
    here = [entry for entry in given.entries if entry.round == given.round]
    if not any(isinstance(entry, AcceptedByCheck) for entry in here):
        raise NotReadyError(given.work, "SDS's check hasn't accepted it in this round")
    if not any(isinstance(entry, StageLine) and entry.stage is Stage.VERIFY for entry in here):
        raise NotReadyError(given.work, "Verify has no line in this round")
    databases = approved_databases(given)
    if not databases:
        raise NotReadyError(given.work, "the approved version names no database")
    return databases


def _backup(given: Given, database: str, member: str) -> Ask:
    return Ask(
        name=after_retries(given, f"the backup of the database {database}"),
        what=WHAT,
        module=SECRET_STORE,
        ask=backup_call.ask(database, backup_call.ask_id_of(given.work_name(), database)),
        may_act_on=(member,),
        line=f"the secret store module is asked to back up the database {database}",
        tries_used=TRIES_USED,
    )


def _read(given: Given, data: object, database: str, member: str) -> ReadReply[BackupAnswer]:
    answer = backup_call.read_reply(
        data, database, backup_call.ask_id_of(given.work_name(), database)
    )
    couldnt_check = answer.answer is Backup.COULDNT_CHECK
    if couldnt_check and answer.reason != backup_call.COULDNT_BACK_UP:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, of=WHAT)
    backed_up = answer.answer is Backup.BACKED_UP
    return ReadReply(answer, couldnt_check, (member,) if backed_up else ())
