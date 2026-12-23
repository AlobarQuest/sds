"""Release's stage, up to the write's reply: this round's candidate, put on the default branch.

Release runs only on the acceptance the work's door calls for (rule 10). The stage reads the door
from Intake's line. Work someone asked for needs the client's `Accepted` in this round, after
Verify's line, or, in a rebuilt round, SDS's `AcceptedAsTheSameChange` in this round (D-136). Work
something happened to start needs SDS's check's `AcceptedByCheck` in this round. One door's
acceptance never stands in for the other's, and a door that can't be read is refused by name.

A restart of a member's app (house rule 4) has no candidate: `restart` asks the landlord to restart
the app, then reads its health. Nor has a backup of the member's databases (house rule 5): `backup`
asks the landlord to back up each database the approved version names.

Otherwise it puts live this round's candidate, the one Verify checked (rule 27): Verify's line in
this round says done, and Make's `Made` is in the record. Release reached with nothing made, a
candidate with no commit, and a work that names no member are each refused by name, with no call:
work that changes only a setting isn't released until the Warden decides it (D-160). A statement may
name settings and databases, and nothing else; anything else is refused by name. Each setting's
value is the approved proposal version's (D-160), read with the record helper Verify reads it with:
a statement setting with no value there broke Verify's guarantee and raises, and nothing blank is
ever set. A database is one Make named because the round changes a migration (D-172): after the
merge and the sets, and before the deploy, Release asks the landlord to run the member's migration
command on it (`sds.release.migrations`), with the command the member's footprint Make part picks,
which the conveyor passes in for such work. A setting whose name isn't one the landlord can set, a
setting or a database for a member whose app doesn't deploy, so there's no app to set it on or to
run its migrations from, and a database for a member whose footprint names no migrations, are
refused by name before the write. So is a database for a member whose footprint, or the statement,
names two for its one app: the run uses the app's own settings, which say one database, and nothing
says yet which name is that one, so neither is migrated. A database with no Make part given
raises an error by name, since the stage never reads one.

Every step is given the member's footprint Release part, which the conveyor reads and passes in;
with none, the stage raises an error by name, since it never reads one. Before the write is first
asked at its naming in this round, for an app that deploys, `sds.release.health_before` asks the
health module whether the app answers its health check (D-154). Passed and failed both go on to
the write; a failed read isn't a failed round and adds no line or fact. An app that doesn't deploy
has no read.

The Release part also names the member's features that are off, by the onboarding in force. With
Deploy off, the change is merged and nothing is deployed: no health read, set, run, or deploy is
asked, and the done line says so. A statement that needs a feature that's off is refused by name
before the write, so nothing is half done: a setting needs Deploy, and a database Deploy and
Migrations. Once a set, a run, or the deploy may have acted in this round (`deploy.began`), Release
goes on to the end, whatever is turned off meanwhile, since stopping there would leave the app half
changed. Features that can't be read refuse the step at the conveyor, as the footprint does.

Until this round's reply is in the record, the stage gives back one call to the GitHub module: put
the candidate's commit on the default branch while it's at the candidate's base, the commit Verify
saw. It may act on the work's member and delete nothing (rule 25). The module reads the default
branch's rule. For a branch that doesn't require a pull request, it moves the branch forward to the
candidate's commit. For one that requires a pull request and refuses one that's behind it, it merges
the round's branch through a pull request, with a merge commit, and replies merged. For one that
requires a pull request and doesn't refuse one that's behind it, it merges nothing and refuses. A
reply from another round never answers it. The stage reads the latest try's reply in this round
(`this_round.tries`).

The reply is read only when the module itself replied: SDS doesn't take a person's word that a merge
landed (rule 16). It's read strictly, and a reply about another candidate or base is couldn't check
(rule 30). Done and already there acted on the member alone; the other answers acted on nothing.
When the module itself answers couldn't check, the stage asks the write again, with the same ask,
up to `this_round.TRIES` tries (rule 21). That's safe because the module answers already there for
a merge that landed. After the last try's couldn't check, it raises `CouldntCheckError` by name. A
reply a person gave, one that can't be read, and every other answer are never asked again.

After done, merged, or already there, this round's write landed (`merged_in_this_round`), and what
Release gives out is the footprint Release part's (D-134), with the commit the write put live
(`sds.release.merged`): the candidate's commit, the one Verify checked (rule 27), never the commit
a done or already there reply names, which can be a later one; or, merged, the merge commit, once
its tree is the candidate's tree, so the files put live are the ones Verify checked (rule 27). A
merge commit whose tree isn't the candidate's gives the work out as stuck, and nothing is said to be
live. For an app that doesn't deploy, Release's done line names that commit. For an app that
deploys, `sds.release.deploy` reads the head, sets the statement's settings, runs the member's
migrations on its database, and reads the head again when there are any, deploys, and reads the
commit the app runs, each with that commit, and gives the done line only once the app reports it
running.

GitHub's refusal because the default branch moved, or the pull request was behind it or its head
moved, gives a failed line, with the fact that says so, and no call: the work goes round again at
Make. GitHub's own refusal gives the work out as stuck (D-127), naming the call whose reply holds
the refusal, so the work stops at Release and comes to the Warden; so does the refusal of a branch
that requires a pull request without refusing one that's behind it, which the member's onboarding
requires. After the Warden's retry, the call's name is `PUT` followed by the retry's number
(`this_round.after_retries`), so the reply to the refused call isn't read again, and each retry has
`this_round.TRIES` tries of its own. Each error names the work and its case, and nothing Release
gives back holds the reply's text, its reason, or GitHub's words (rule 23).
"""

from dataclasses import dataclass
from typing import ClassVar, Final

from sds.identity_and_secrets.landlord_set import is_a_variable_name
from sds.identity_and_secrets.rotation_steps import the_rotation
from sds.make.candidate import Candidate
from sds.members_and_directives.footprint import Deploys, DoesntDeploy, MakePart, ReleasePart
from sds.members_and_directives.readiness import ReadyFor
from sds.modules.github import put_call
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.files_changed_call import MODULE
from sds.modules.github.write_answers import Put, PutAnswer, Why
from sds.orchestrator import this_round
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import (
    AcceptedAsTheSameChange,
    AcceptedByCheck,
    Entry,
    Outcome,
    Replied,
    StageLine,
)
from sds.orchestrator.kind_of_work import DOOR, WHY_RELEASE_FAILED, Door, WhyReleaseFailed
from sds.orchestrator.place import (
    backup_of,
    first_entry,
    proposed_here,
    restart_of,
    where_it_stands,
)
from sds.orchestrator.says_why import WorkSaysWhyError
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, Tries, after_retries
from sds.propose.setting_value import SettingValue
from sds.propose.what_it_may_touch import ItemKind
from sds.release import deploy, health_before
from sds.release.backup import release_a_backup
from sds.release.calls import ActedOnError, CouldntCheckError, NotByTheModuleError
from sds.release.migrations import ToMigrate
from sds.release.restart import release_a_restart
from sds.release.rotation import release_a_rotation
from sds.verify.stage import PROPOSED_IN

# The call's name is what it asks.
PUT: Final = put_call.ASKED

BY_THE_CLIENT_MISSING: Final = (
    "work someone asked for has no acceptance by the client in this round, after Verify's line"
)
BY_THE_CHECK_MISSING: Final = (
    "work something happened to start has no acceptance by SDS's check in this round"
)

NOTHING_MADE: Final = "Make made nothing in this round"
VERIFY_NOT_DONE: Final = "Verify's line in this round isn't done"
NO_COMMIT: Final = (
    "the candidate has no commit, and work that changes only a setting isn't released until the "
    "Warden decides it"
)
NOT_ITS_KIND: Final = (
    "the candidate's statement names something that's neither a setting nor a database"
)
NOT_A_NAME: Final = "the candidate's statement names a setting whose name the landlord can't set"
NO_APP: Final = (
    "the candidate's statement names a setting or a database, and the member's app doesn't deploy, "
    "so there's no app to set it on or to run its migrations from"
)
NO_MIGRATIONS: Final = (
    "the candidate's statement names a database, and the member's footprint names no migrations"
)
TWO_DATABASES: Final = (
    "the member's migrations name more than one database for its one app, and nothing says which "
    "one the app's own settings reach, so none is migrated"
)
NO_MEMBER: Final = "the work names no member"

DOESNT_DEPLOY: Final = "is on the default branch, and the member's app doesn't deploy from it"
DEPLOY_IS_OFF: Final = (
    "is on the default branch, and SDS deployed nothing, since Deploy is off for the member"
)
MOVED_LINE: Final = "the default branch moved after Verify"
STUCK_LINE: Final = "GitHub refused the write for its own reason, so the work is stuck at Release"
NO_BEHIND_RULE_LINE: Final = (
    "the default branch requires a pull request and doesn't refuse one that's behind it, so "
    "nothing was merged and the work is stuck at Release"
)
TREE_MISMATCH_LINE: Final = (
    "the merge commit's files aren't the candidate's, so nothing is live and the work is stuck at "
    "Release"
)
TRIES_USED: Final = f"the GitHub module couldn't check the write in any of its {TRIES} tries"


class NotAcceptedError(WorkSaysWhyError):
    """The work doesn't hold the acceptance its door calls for, in this round. `case` is fixed
    words."""

    def __init__(self, work: str, case: str) -> None:
        super().__init__(work, f"Release isn't accepted: {case}")


class NotReleasableError(WorkSaysWhyError):
    """This round's candidate can't be put live whole, so no call is made. `case` is fixed words."""

    def __init__(self, work: str, case: str) -> None:
        super().__init__(work, f"Release can't put this round's candidate live: {case}")


OFF_ITS_BASE: Final = (
    "the write was refused as a candidate not built on the commit Verify saw, which Verify's pass "
    "proved it is"
)
NO_VALUE: Final = (
    "a setting the statement names has no value in the approved proposal version, which Verify's "
    "pass proved it has"
)
NO_VERSION: Final = "no approved proposal version is stored, which Verify's pass read"


class BrokenGuaranteeError(WorkSaysWhyError):
    """What Verify's pass proved doesn't hold: GitHub's write says the candidate isn't built on its
    base, which Verify's files read refuses; or a setting the statement names has no approved value,
    which Verify's statement check refuses."""

    def __init__(self, work: str, case: str = OFF_ITS_BASE) -> None:
        super().__init__(work, case)


class NoMakePartError(WorkSaysWhyError):
    """The stage was given no footprint Make part to name the member's migration command, for a
    candidate whose statement names a database: the conveyor reads it, and the stage never
    does."""

    def __init__(self, work: str) -> None:
        super().__init__(work, "Release was given no footprint Make part to run migrations")


class NoReleasePartError(WorkSaysWhyError):
    """The stage was given no footprint Release part to say whether the app is read before the
    write, or what Release gives out after the merge: the conveyor reads it, and the stage never
    does."""

    def __init__(self, work: str) -> None:
        super().__init__(work, "Release was given no footprint Release part")


@dataclass(frozen=True, kw_only=True)
class ReleaseStage:
    stage: ClassVar[Stage] = Stage.RELEASE

    def run(self, given: Given) -> Returned:
        rotation = the_rotation(given)
        if rotation is not None:
            return release_a_rotation(given, rotation)
        restart = restart_of(given.work, given.entries)
        if restart is not None:
            return release_a_restart(given, restart)
        backup = backup_of(given.work, given.entries)
        if backup is not None:
            return release_a_backup(given, backup)
        write = _the_write(given)
        if write.read is None:
            part = _the_part(given)
            _check_an_app(given, part, write)
            before = health_before.before_the_write(given, part)
            return _put(write.name, write) if before is None else before
        replied, answer = write.read
        again = write.tried.asked_again(answer.answer is Put.COULDNT_CHECK)
        if again is not None:
            return _put(again, write)
        return _after_the_write(given, write, replied, answer)


def merged_in_this_round(given: Given) -> bool:
    """Whether this round's write landed: the latest try's reply is by the module itself, and reads
    as done or already there. While no try has a reply, it's false from the record alone, before
    any acceptance or candidate is read. With a reply in, it's read on `run`'s own path, and raises
    what `run` raises for the same given."""
    if this_round.tries(given, _call_name(given)).replied is None:
        return False
    read = _the_write(given).read
    return read is not None and read[1].answer in put_call.HOLDS_A_COMMIT


@dataclass(frozen=True)
class _Write:
    """This round's write: its call's name, what it puts and on whose branch, the settings it sets
    and the databases it migrates after the merge, its tries, and the latest try's reply with its
    answer, or None while no try has a reply."""

    name: str
    commit: str
    base: str
    member: str
    settings: tuple[SettingValue, ...]
    databases: tuple[str, ...]
    tried: Tries
    read: tuple[Replied, PutAnswer] | None


def _the_write(given: Given) -> _Write:
    """Release's one path to this round's write: the acceptance, the candidate Verify checked, the
    work's member, and the latest try's reply, read. Each refusal raises by name."""
    _check_accepted(given)
    candidate = _candidate(given)
    commit, base = _releasable(given, candidate)
    settings = _settings(given, candidate)
    databases = tuple(item for kind, item in candidate.statement if kind is ItemKind.DATABASE)
    member = _member(given)
    name = _call_name(given)
    tried = this_round.tries(given, name)
    if tried.replied is None:
        return _Write(name, commit, base, member, settings, databases, tried, None)
    answer = _read(given, tried.replied, member, commit, base)
    read = (tried.replied, answer)
    return _Write(name, commit, base, member, settings, databases, tried, read)


def _call_name(given: Given) -> str:
    """The write's call name in this round: `PUT`, or after the Warden's retries, a name that
    counts them."""
    return after_retries(given, PUT)


def _put(name: str, write: _Write) -> Returned:
    call = ModuleCall(
        name=name,
        ask=put_call.ask(write.commit, write.base),
        module=MODULE,
        may_act_on=(write.member,),
        may_delete=(),
    )
    return Returned(
        Outcome.CALL,
        "the GitHub module is asked to put the candidate on the default branch",
        call=call,
    )


def _check_accepted(given: Given) -> None:
    place = where_it_stands(given.work, given.entries)
    if place is None or place.door is None:
        raise NotAcceptedError(given.work, DOOR.unread)
    if place.door is Door.SOMEONE_ASKED:
        if not (place.accepted or _in_this_round(given, AcceptedAsTheSameChange)):
            raise NotAcceptedError(given.work, BY_THE_CLIENT_MISSING)
        return
    if not _in_this_round(given, AcceptedByCheck):
        raise NotAcceptedError(given.work, BY_THE_CHECK_MISSING)


def _in_this_round(given: Given, kind: type[Entry]) -> bool:
    return any(isinstance(entry, kind) and entry.round == given.round for entry in given.entries)


def _candidate(given: Given) -> Candidate:
    """This round's candidate, which Verify's done line in this round checked."""
    candidate = this_round.candidate(given)
    if candidate is None:
        raise NotReleasableError(given.work, NOTHING_MADE)
    verified = next(
        (
            entry.outcome
            for entry in given.entries
            if isinstance(entry, StageLine)
            and (entry.stage, entry.round) == (Stage.VERIFY, given.round)
        ),
        None,
    )
    if verified is not Outcome.DONE:
        raise NotReleasableError(given.work, VERIFY_NOT_DONE)
    return candidate


def _releasable(given: Given, candidate: Candidate) -> tuple[str, str]:
    """The candidate's commit and base: what's put on the default branch, and the commit Verify
    saw there."""
    if candidate.commit is None or candidate.base is None:
        raise NotReleasableError(given.work, NO_COMMIT)
    if any(kind not in (ItemKind.SETTING, ItemKind.DATABASE) for kind, _ in candidate.statement):
        raise NotReleasableError(given.work, NOT_ITS_KIND)
    return candidate.commit, candidate.base


def _settings(given: Given, candidate: Candidate) -> tuple[SettingValue, ...]:
    """Each setting the candidate's statement names, in its order, with the value the approved
    proposal version holds for it (D-160). A statement with no settings reads no version."""
    names = [item for kind, item in candidate.statement if kind is ItemKind.SETTING]
    if not names:
        return ()
    if not all(is_a_variable_name(name) for name in names):
        raise NotReleasableError(given.work, NOT_A_NAME)
    approved = proposed_here(given.entries, Stage.PROPOSE, PROPOSED_IN)
    if approved is None:
        raise BrokenGuaranteeError(given.work, NO_VERSION)
    values = {setting.name: setting for setting in approved.version.settings}
    if not all(name in values for name in names):
        raise BrokenGuaranteeError(given.work, NO_VALUE)
    return tuple(values[name] for name in names)


def _check_an_app(given: Given, part: ReleasePart, write: _Write) -> None:
    """A setting is set on the member's app, and a migration runs from it, so a member whose app
    doesn't deploy has none to set it on or run it from, and is refused by name; so is a database
    for a member whose footprint names no migrations, or two databases for its app."""
    if (write.settings or write.databases) and isinstance(part, DoesntDeploy):
        raise NotReleasableError(given.work, NO_APP)
    if isinstance(part, Deploys) and not deploy.began(given):
        _check_features(given, part, write)
    _to_migrate(given, write)


def _check_features(given: Given, part: Deploys, write: _Write) -> None:
    """A setting needs Deploy, and a database Deploy and Migrations: with one off, the app would
    keep running its old code on what was changed for the new."""
    needs = {
        ReadyFor.DEPLOY: bool(write.settings or write.databases),
        ReadyFor.MIGRATIONS: bool(write.databases),
    }
    off = [feature.value for feature, needed in needs.items() if needed and feature in part.off]
    if off:
        which = f"{' and '.join(off)}, which {'is' if len(off) == 1 else 'are'} off for the member"
        raise NotReleasableError(given.work, f"the candidate's statement needs {which}")


def _to_migrate(given: Given, write: _Write) -> ToMigrate | None:
    """The statement's one database, with the migration command the member's footprint picks; None
    for a statement that names none."""
    if not write.databases:
        return None
    make_part: MakePart | None = given.make_part
    if make_part is None:
        raise NoMakePartError(given.work)
    if make_part.migrations is None:
        raise NotReleasableError(given.work, NO_MIGRATIONS)
    database, *others = write.databases
    if others or len(make_part.migrations.databases) > 1:
        raise NotReleasableError(given.work, TWO_DATABASES)
    return ToMigrate(make_part.migrations.command, database)


def _member(given: Given) -> str:
    first = first_entry(given.work, given.entries)
    if first is None:
        raise NotReleasableError(given.work, NO_MEMBER)
    return first.member


def _read(given: Given, replied: Replied, member: str, commit: str, base: str) -> PutAnswer:
    if not this_round.by_the_module(replied):
        raise NotByTheModuleError(given.work)
    try:
        answer = put_call.read_reply(replied.reply.data, commit, base)
    except CouldntCheck as unread:
        # Not swallowed: raised again by name, with the read's fixed reason.
        raise CouldntCheckError(given.work, str(unread)) from None
    landed = answer.answer in put_call.HOLDS_A_COMMIT
    if replied.reply.acted_on != ((member,) if landed else ()):
        raise ActedOnError(given.work)
    return answer


def _after_the_write(given: Given, write: _Write, replied: Replied, answer: PutAnswer) -> Returned:
    """A moved default branch gives a failed line with the fact that says so. GitHub's own refusal,
    the refusal of a branch with no rule against a pull request that's behind it, and a merge commit
    whose tree isn't the candidate's give the work out as stuck, on the reply's own call name: after
    an asked-again try, that's the later try's. A candidate refused as off its base, and the last
    try's couldn't check, raise by name. The answers left, done, merged, and already there, are a
    merge that landed, and give what the footprint's Release part calls for."""
    if answer.why is Why.CANDIDATE:
        raise BrokenGuaranteeError(given.work, OFF_ITS_BASE)
    if answer.why is Why.BRANCH_MOVED:
        moved = WHY_RELEASE_FAILED.said(WhyReleaseFailed.THE_DEFAULT_BRANCH_MOVED)
        return Returned(Outcome.FAILED, MOVED_LINE, facts=(moved,))
    if answer.why is Why.GITHUB:
        return Returned(Outcome.STUCK, STUCK_LINE, stuck_on=replied.call_name)
    if answer.why is Why.NO_BEHIND_RULE:
        return Returned(Outcome.STUCK, NO_BEHIND_RULE_LINE, stuck_on=replied.call_name)
    if answer.answer is Put.COULDNT_CHECK:
        raise CouldntCheckError(given.work, TRIES_USED)
    if answer.answer is Put.MERGED and answer.tree != answer.candidate_tree:
        return Returned(Outcome.STUCK, TREE_MISMATCH_LINE, stuck_on=replied.call_name)
    commit = answer.commit if answer.answer is Put.MERGED else write.commit
    assert commit is not None
    return _after_the_merge(given, write, commit)


def _the_part(given: Given) -> ReleasePart:
    part = given.release_part
    if part is None:
        raise NoReleasePartError(given.work)
    return part


def _after_the_merge(given: Given, write: _Write, commit: str) -> Returned:
    """`commit` is what the write put live: the candidate's, the one Verify checked, or the merge
    commit whose files are the candidate's (rule 27). A done or already there reply's commit can be
    a later one on the default branch, so it's never the one named."""
    part = _the_part(given)
    _check_an_app(given, part, write)
    named = "candidate's commit" if commit == write.commit else "merge commit"
    if isinstance(part, DoesntDeploy):
        return Returned(Outcome.DONE, f"the {named} {commit} {DOESNT_DEPLOY}")
    if ReadyFor.DEPLOY in part.off and not deploy.began(given):
        return Returned(Outcome.DONE, f"the {named} {commit} {DEPLOY_IS_OFF}")
    to_migrate = _to_migrate(given, write)
    return deploy.after_the_merge(given, part, write.member, commit, write.settings, to_migrate)
