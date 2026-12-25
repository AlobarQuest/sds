"""What each kind of entry holds besides what every entry of its table holds, as JSON and back.

`KINDS` is the one list of the kinds of entry about a work that the record knows, and
`MEMBER_KINDS` of the kinds of entry about a member.
"""

from collections.abc import Callable
from dataclasses import dataclass
from dataclasses import fields as dataclass_fields
from datetime import datetime
from typing import Any, TypedDict

from sds.checks.result import Answer as CheckAnswer
from sds.identity_and_secrets.values import Fingerprint
from sds.make.candidate import Candidate, CandidateRefusedError
from sds.members_and_directives.footprint import Migrations
from sds.members_and_directives.onboarding_proposal import (
    AppToCreate,
    DatabaseToCreate,
    FeatureAnswer,
    FeatureMissing,
    FeatureUnread,
    ToCreate,
)
from sds.members_and_directives.readiness import AddedBy, Missing, ReadyFor, Unread
from sds.orchestrator.actors import Actor
from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import (
    Accepted,
    AcceptedAsTheSameChange,
    AcceptedByCheck,
    Answer,
    Answered,
    BrokenDown,
    Called,
    CameToTheWarden,
    Cancelled,
    Closed,
    DraftTried,
    Entry,
    Expired,
    Happened,
    Held,
    LaunchLeft,
    Lifted,
    Made,
    ModelSendStarted,
    ModelSent,
    Moved,
    NotAccepted,
    Outcome,
    Proposed,
    Reminded,
    Replied,
    Requested,
    Retried,
    SecretToRotate,
    StageLine,
    Stopped,
    Stuck,
    WhyLeft,
    WhyRotate,
    case_named,
    stop_a_close_ends,
    stop_number,
)
from sds.orchestrator.exposures import Exposed, MarkedRotated, ToldOfExposure
from sds.orchestrator.stages import Stage
from sds.propose.advisory import Advisory
from sds.propose.dependency import Dependency
from sds.propose.proposal_version import ProposalVersion
from sds.propose.refusals import Refusal
from sds.propose.setting_value import SettingValue
from sds.propose.what_it_may_touch import EntryRefusedError, ItemKind, WhatItMayTouch, entry_of
from sds.record.call_bodies import body_of_call, call_of
from sds.record.fields import FieldError, Fields, as_texts
from sds.record.member_entries import MemberEntry, MemberName, Reported
from sds.record.member_parts import (
    AppAt,
    DirectiveChanged,
    DirectiveSet,
    HouseRuleSwitched,
    HowOnboarded,
    Onboarded,
    VersionLimitChanged,
    VersionLimitSet,
    subject_and_number,
)
from sds.record.onboarding_entries import OnboardingAnswered, OnboardingProposed
from sds.record.record_backups import RecordBackedUp
from sds.record.take_over_body import take_over_of
from sds.record.works_deleted import WorkDeleted


class Common(TypedDict):
    """What every entry about a work holds."""

    work: str
    stage: Stage
    round: int
    by: Actor
    at: datetime


class MemberCommon(TypedDict):
    """What every entry about a member holds."""

    member: MemberName
    by: Actor
    at: datetime


@dataclass(frozen=True)
class Kind[C, E]:
    """`entry` makes the entry from what every entry of its table holds, its name, and its body."""

    body: Callable[[Any], dict[str, object]]
    entry: Callable[[C, str, Fields], E]


def _no_body(entry: Entry) -> dict[str, object]:
    return {}


def _moved(common: Common, name: str, fields: Fields) -> Entry:
    return Moved(**common)


def _accepted(common: Common, name: str, fields: Fields) -> Entry:
    return Accepted(**common)


def _not_accepted_body(entry: NotAccepted) -> dict[str, object]:
    return {"reason": entry.reason}


def _not_accepted(common: Common, name: str, fields: Fields) -> Entry:
    return NotAccepted(**common, reason=fields.text_or_none("reason"))


def _accepted_by_check(common: Common, name: str, fields: Fields) -> Entry:
    return AcceptedByCheck(**common)


def _accepted_as_the_same_change_body(entry: AcceptedAsTheSameChange) -> dict[str, object]:
    return {"matched_round": entry.matched_round}


def _accepted_as_the_same_change(common: Common, name: str, fields: Fields) -> Entry:
    return AcceptedAsTheSameChange(**common, matched_round=fields.number("matched_round"))


def _ended_body(entry: Cancelled | Closed) -> dict[str, object]:
    """An entry with no account keeps an empty body, as every row stored before it held one."""
    return {} if entry.account is None else {"account": entry.account}


def _account(fields: Fields) -> str | None:
    """A row stored before entries held an account has none (rule 28)."""
    return fields.text("account") if fields.has("account") else None


def _cancelled(common: Common, name: str, fields: Fields) -> Entry:
    return Cancelled(**common, account=_account(fields))


def _closed(common: Common, name: str, fields: Fields) -> Entry:
    """Its name says whether it's a second close, and which stop it ends, so a row stored before the
    second close, named "", reads as a first close (rule 28)."""
    return Closed(**common, account=_account(fields), ends_stop=stop_a_close_ends(name))


def _came_to_the_warden_body(entry: CameToTheWarden) -> dict[str, object]:
    return {"case": entry.case.value}


def _came_to_the_warden(common: Common, name: str, fields: Fields) -> Entry:
    return CameToTheWarden(**common, case=case_named(fields.text("case")))


def _stuck(common: Common, name: str, fields: Fields) -> Entry:
    """Its call name is the row's name, so it has no body."""
    return Stuck(**common, call_name=name)


def _held_body(entry: Held) -> dict[str, object]:
    """A hold with nothing rolled back names no commit, so its body is empty."""
    return {} if entry.commit is None else {"commit": entry.commit}


def _held(common: Common, name: str, fields: Fields) -> Entry:
    """A body with no commit is a hold with nothing rolled back; every row stored before it holds
    one (rule 28)."""
    return Held(**common, commit=fields.text("commit") if fields.has("commit") else None)


def _lifted(common: Common, name: str, fields: Fields) -> Entry:
    return Lifted(**common)


def _launch_left_body(entry: LaunchLeft) -> dict[str, object]:
    return {"why": entry.why.value}


def _launch_left(common: Common, name: str, fields: Fields) -> Entry:
    return LaunchLeft(**common, why=WhyLeft(fields.text("why")))


def _retried(common: Common, name: str, fields: Fields) -> Entry:
    """Its call name, or at Watch and report the name of the stop it lifts, is the row's name, so
    it has no body."""
    return Retried(**common, call_name=name)


def _requested_body(entry: Requested) -> dict[str, object]:
    return {"text": entry.text, "client": entry.client, "member": entry.member}


def _requested(common: Common, name: str, fields: Fields) -> Entry:
    return Requested(
        **common,
        text=fields.text("text"),
        client=fields.text("client"),
        member=fields.text("member"),
    )


def _happened_body(entry: Happened) -> dict[str, object]:
    return {"client": entry.client, "member": entry.member, "fact": entry.fact, "kind": entry.kind}


def _happened(common: Common, name: str, fields: Fields) -> Entry:
    return Happened(
        **common,
        client=fields.text("client"),
        member=fields.text("member"),
        fact=fields.text("fact"),
        kind=fields.text("kind"),
    )


def _secret_to_rotate_body(entry: SecretToRotate) -> dict[str, object]:
    return {
        "client": entry.client,
        "secret": entry.secret,
        "why": entry.why.value,
        "fact": entry.fact,
        "kind": entry.kind,
    }


def _secret_to_rotate(common: Common, name: str, fields: Fields) -> Entry:
    return SecretToRotate(
        **common,
        client=fields.text("client"),
        secret=fields.text("secret"),
        why=WhyRotate(fields.text("why")),
        fact=fields.text("fact"),
        kind=fields.text("kind"),
    )


def _exposed_body(entry: Exposed) -> dict[str, object]:
    return {
        "client": entry.client,
        "secret": entry.secret,
        "fact": entry.fact,
        "member": entry.member,
    }


def _exposed(common: Common, name: str, fields: Fields) -> Entry:
    return Exposed(
        **common,
        client=fields.text("client"),
        secret=fields.text("secret"),
        fact=fields.text("fact"),
        member=fields.text_or_none("member"),
    )


def _told_of_exposure_body(entry: ToldOfExposure) -> dict[str, object]:
    """Its number is the entry's name."""
    return {"warden": entry.warden}


def _told_of_exposure(common: Common, name: str, fields: Fields) -> Entry:
    return ToldOfExposure(**common, number=int(name), warden=fields.take("warden", bool))


def _marked_rotated(common: Common, name: str, fields: Fields) -> Entry:
    return MarkedRotated(**common)


def _record_backed_up_body(entry: RecordBackedUp) -> dict[str, object]:
    """Its night is the entry's name."""
    return {"time": entry.time.isoformat(), "size": entry.size, "sha256": entry.sha256.sha256}


def _record_backed_up(common: Common, name: str, fields: Fields) -> Entry:
    return RecordBackedUp(
        **common,
        night=datetime.fromisoformat(name),
        time=datetime.fromisoformat(fields.text("time")),
        size=fields.number("size"),
        sha256=Fingerprint(fields.text("sha256")),
    )


def _work_deleted_body(entry: WorkDeleted) -> dict[str, object]:
    """When it was deleted is the entry's name."""
    return {"entries": entry.entries}


def _work_deleted(common: Common, name: str, fields: Fields) -> Entry:
    return WorkDeleted(
        **common, deleted_at=datetime.fromisoformat(name), entries=fields.number("entries")
    )


def _proposed_body(entry: Proposed) -> dict[str, object]:
    """The version's stored content, and nothing more: its number is the entry's name."""
    return entry.version.content()


def _proposed(common: Common, name: str, fields: Fields) -> Entry:
    """`int` takes a name such as "01"; reading the row then finds that its name doesn't match."""
    version = ProposalVersion(
        restatement=fields.text("restatement"),
        what_would_change=fields.text("what_would_change"),
        may_touch=WhatItMayTouch(fields.each("may_touch", _may_touch_entry)),
        client=fields.text("client"),
        member=fields.text_or_none("member"),
        what_the_client_sees=fields.text("what_the_client_sees"),
        breaks_asked_for=fields.texts("breaks_asked_for"),
        follow_ups=fields.texts("follow_ups"),
        kind=fields.text_or_none("kind"),
        dependency=_dependency(fields),
        advisory=_advisory(fields),
        settings=fields.each("settings", _setting),
    )
    return Proposed(**common, number=int(name), version=version)


def _broken_down_body(entry: BrokenDown) -> dict[str, object]:
    """The tasks alone: the version's number is the entry's name."""
    return {"tasks": list(entry.tasks)}


def _broken_down(common: Common, name: str, fields: Fields) -> Entry:
    return BrokenDown(**common, number=int(name), tasks=fields.texts("tasks"))


def _draft_tried_body(entry: DraftTried) -> dict[str, object]:
    """What the try cost, and why its draft wasn't used, or null for one that was: the try's number
    is the entry's name."""
    reason = None if entry.reason is None else entry.reason.value
    return {"cost": entry.cost, "reason": reason}


def _draft_tried(common: Common, name: str, fields: Fields) -> Entry:
    said = fields.text_or_none("reason")
    reason = None if said is None else Refusal(said)
    return DraftTried(**common, number=int(name), cost=fields.number("cost"), reason=reason)


def _model_send_started_body(entry: ModelSendStarted) -> dict[str, object]:
    """The call, the send's number, and the most it may cost: the name is made of the first two."""
    return {"call_name": entry.call_name, "number": entry.number, "most_cost": entry.most_cost}


def _model_send_started(common: Common, name: str, fields: Fields) -> Entry:
    return ModelSendStarted(
        **common,
        call_name=fields.text("call_name"),
        number=fields.number("number"),
        most_cost=fields.number("most_cost"),
    )


def _model_sent_body(entry: ModelSent) -> dict[str, object]:
    """The call, the send's number, and its cost: the name is made of the first two."""
    return {"call_name": entry.call_name, "number": entry.number, "cost": entry.cost}


def _model_sent(common: Common, name: str, fields: Fields) -> Entry:
    return ModelSent(
        **common,
        call_name=fields.text("call_name"),
        number=fields.number("number"),
        cost=fields.number("cost"),
    )


def _dependency(fields: Fields) -> Dependency | None:
    """Null, or exactly its three texts. Its own refusal names the part and repeats nothing, so the
    row says it."""
    held = fields.fields_or_none("dependency")
    if held is None:
        return None
    try:
        dependency = Dependency(name=held.text("name"), old=held.text("old"), new=held.text("new"))
        held.end()
    except ValueError as error:
        raise FieldError(f"its dependency: {error}") from None
    return dependency


def _advisory(fields: Fields) -> Advisory | None:
    """Null, or exactly its ids and its range. Its own refusal names the part and repeats nothing,
    so the row says it."""
    held = fields.fields_or_none("advisory")
    if held is None:
        return None
    try:
        advisory = Advisory(ids=held.texts("ids"), vulnerable=held.text("vulnerable"))
        held.end()
    except ValueError as error:
        raise FieldError(f"its advisory: {error}") from None
    return advisory


def _setting(value: object) -> SettingValue:
    """Exactly an object of two texts, the name and the value. Its own refusal names the part and
    repeats nothing, so the row says it; whether the version takes the name is the version's."""
    try:
        held = Fields(value)
        setting = SettingValue(name=held.text("name"), value=held.text("value"))
        held.end()
    except ValueError as error:
        raise FieldError(f"its settings: {error}") from None
    return setting


def _may_touch_entry(value: object) -> tuple[ItemKind, str]:
    """The list's own reader, whose refusal names why and repeats nothing, so the row says it."""
    try:
        return entry_of(value)
    except EntryRefusedError as error:
        raise FieldError(str(error)) from None


def _made_body(entry: Made) -> dict[str, object]:
    """The candidate's content, with a missing commit and base as null."""
    return entry.candidate.content()


def _made(common: Common, name: str, fields: Fields) -> Entry:
    """The candidate's own refusal names why and repeats nothing, so the row says it."""
    try:
        candidate = Candidate(
            commit=fields.text_or_none("commit"),
            base=fields.text_or_none("base"),
            statement=fields.each("statement", _may_touch_entry),
        )
    except CandidateRefusedError as error:
        raise FieldError(str(error)) from None
    return Made(**common, candidate=candidate)


def _answered_body(entry: Answered) -> dict[str, object]:
    """Its number is the entry's name."""
    return {
        "fingerprint": entry.fingerprint.sha256,
        "answer": entry.answer.value,
        "reason": entry.reason,
    }


def _answered(common: Common, name: str, fields: Fields) -> Entry:
    return Answered(
        **common,
        number=int(name),
        fingerprint=Fingerprint(fields.text("fingerprint")),
        answer=Answer(fields.text("answer")),
        reason=fields.text_or_none("reason"),
    )


def _reminded(common: Common, name: str, fields: Fields) -> Entry:
    """Its number is the entry's name, so it has no body."""
    return Reminded(**common, number=int(name))


def _expired_body(entry: Expired) -> dict[str, object]:
    """Its number is the entry's name."""
    return {"fingerprint": entry.fingerprint.sha256}


def _expired(common: Common, name: str, fields: Fields) -> Entry:
    return Expired(**common, number=int(name), fingerprint=Fingerprint(fields.text("fingerprint")))


def _stopped_body(entry: Stopped) -> dict[str, object]:
    return {"reason": entry.reason}


def _stopped(common: Common, name: str, fields: Fields) -> Entry:
    """Its number is the row's name, so a row stored before stops were numbered, named "", reads as
    the first stop at its place (rule 28)."""
    return Stopped(**common, number=stop_number(name), reason=fields.text("reason"))


def _line_body(entry: StageLine) -> dict[str, object]:
    return {
        "outcome": entry.outcome.value,
        "line": entry.line,
        "names": list(entry.names),
        "facts": [list(fact) for fact in entry.facts],
    }


def _line(common: Common, name: str, fields: Fields) -> Entry:
    return StageLine(
        **common,
        outcome=Outcome(fields.text("outcome")),
        line=fields.text("line"),
        names=fields.texts("names"),
        facts=fields.each("facts", _pair),
    )


def _pair(value: object) -> tuple[str, str]:
    name, said = as_texts(value, 2)
    return name, said


def _called_body(entry: Called) -> dict[str, object]:
    return {"call": body_of_call(entry.call), "stands_in_for": entry.stands_in_for}


def _called(common: Common, name: str, fields: Fields) -> Entry:
    call = call_of(name, fields.take("call", dict))
    return Called(**common, call=call, stands_in_for=fields.text_or_none("stands_in_for"))


def _replied_body(entry: Replied) -> dict[str, object]:
    reply = entry.reply
    return {
        "data": reply.data,
        "acted_on": list(reply.acted_on),
        "deleted": list(reply.deleted),
        "cost": reply.cost,
        "stood_in_for": entry.stood_in_for,
    }


def _replied(common: Common, name: str, fields: Fields) -> Entry:
    """A reply is by its entry's actor, so the actor is kept once."""
    reply = Reply(
        by=common["by"],
        data=fields.text("data"),
        acted_on=fields.texts("acted_on"),
        deleted=fields.texts("deleted"),
        cost=fields.number("cost"),
    )
    stood_in_for = fields.text_or_none("stood_in_for")
    return Replied(**common, call_name=name, reply=reply, stood_in_for=stood_in_for)


KINDS: dict[type[Entry], Kind[Common, Entry]] = {
    Requested: Kind(_requested_body, _requested),
    Happened: Kind(_happened_body, _happened),
    SecretToRotate: Kind(_secret_to_rotate_body, _secret_to_rotate),
    Exposed: Kind(_exposed_body, _exposed),
    ToldOfExposure: Kind(_told_of_exposure_body, _told_of_exposure),
    MarkedRotated: Kind(_no_body, _marked_rotated),
    RecordBackedUp: Kind(_record_backed_up_body, _record_backed_up),
    WorkDeleted: Kind(_work_deleted_body, _work_deleted),
    Moved: Kind(_no_body, _moved),
    StageLine: Kind(_line_body, _line),
    Called: Kind(_called_body, _called),
    Replied: Kind(_replied_body, _replied),
    DraftTried: Kind(_draft_tried_body, _draft_tried),
    ModelSendStarted: Kind(_model_send_started_body, _model_send_started),
    ModelSent: Kind(_model_sent_body, _model_sent),
    BrokenDown: Kind(_broken_down_body, _broken_down),
    Proposed: Kind(_proposed_body, _proposed),
    Answered: Kind(_answered_body, _answered),
    Reminded: Kind(_no_body, _reminded),
    Expired: Kind(_expired_body, _expired),
    Made: Kind(_made_body, _made),
    Accepted: Kind(_no_body, _accepted),
    NotAccepted: Kind(_not_accepted_body, _not_accepted),
    AcceptedByCheck: Kind(_no_body, _accepted_by_check),
    AcceptedAsTheSameChange: Kind(_accepted_as_the_same_change_body, _accepted_as_the_same_change),
    CameToTheWarden: Kind(_came_to_the_warden_body, _came_to_the_warden),
    Cancelled: Kind(_ended_body, _cancelled),
    Closed: Kind(_ended_body, _closed),
    Stopped: Kind(_stopped_body, _stopped),
    Stuck: Kind(_no_body, _stuck),
    Held: Kind(_held_body, _held),
    Lifted: Kind(_no_body, _lifted),
    Retried: Kind(_no_body, _retried),
    LaunchLeft: Kind(_launch_left_body, _launch_left),
}


def _no_member_body(entry: MemberEntry) -> dict[str, object]:
    return {}


def _reported_body(entry: Reported) -> dict[str, object]:
    """A fact with no kind holds what it held before facts had kinds, so a row kept then reads."""
    if entry.kind is None:
        return {"happened": entry.happened}
    values = [list(value) for value in entry.values]
    return {"happened": entry.happened, "kind": entry.kind, "values": values}


def _reported(common: MemberCommon, name: str, fields: Fields) -> MemberEntry:
    """A body with its kind holds its values, and one with its values holds its kind."""
    happened = fields.text("happened")
    if not (fields.has("kind") or fields.has("values")):
        return Reported(**common, fact=name, happened=happened)
    kind = fields.text("kind")
    return Reported(
        **common, fact=name, happened=happened, kind=kind, values=fields.each("values", _pair)
    )


def _onboarded_body(entry: Onboarded) -> dict[str, object]:
    """A member with no migrations holds no `migrations` key, and onboarding done by hand no
    `features` key, so the reader before them, which refuses a key it doesn't know, still reads its
    row."""
    body: dict[str, object] = {"how": entry.how.value, **entry.footprint()}
    if entry.migrations is None:
        del body["migrations"]
    if entry.how is not HowOnboarded.BY_HAND:
        body["features"] = [each.value for each in entry.features]
    return body


def _onboarded(common: MemberCommon, name: str, fields: Fields) -> MemberEntry:
    """Onboarding's body holds no `migrations` key for none, never null, and a body with no
    `features` key names none on."""
    how = HowOnboarded(fields.text("how"))
    features = fields.texts("features") if fields.has("features") else ()
    footprint = _footprint(fields, null_migrations=False)
    on = tuple(ReadyFor(each) for each in features)
    return Onboarded(**common, how=how, features=on, **footprint)


def _footprint(fields: Fields, *, null_migrations: bool) -> dict[str, Any]:
    """A footprint's fields. A body kept before the footprint named databases has none, and reads
    as naming none; a body with no migrations has no `migrations` key, or, where
    `null_migrations`, holds null."""
    databases = fields.texts("databases") if fields.has("databases") else ()
    migrations = None
    if fields.has("migrations"):
        if null_migrations:
            given = fields.fields_or_none("migrations")
        else:
            given = Fields(fields.take("migrations", dict))
        migrations = None if given is None else _migrations(given)
    deploys = fields.fields_or_none("deploys")
    at = None
    if deploys is not None:
        at = AppAt(**{each.name: deploys.text(each.name) for each in dataclass_fields(AppAt)})
        deploys.end()
    return {
        "owner": fields.text("owner"),
        "repository": fields.text("repository"),
        "resource": fields.text("resource"),
        "npm": fields.take("npm", bool),
        "commands": fields.texts("commands"),
        "databases": databases,
        "deploys": at,
        "migrations": migrations,
    }


def _migrations(given: Fields) -> Migrations:
    migrations = Migrations(given.text("command"), given.text("path"), given.texts("databases"))
    given.end()
    return migrations


def _onboarding_proposed_body(entry: OnboardingProposed) -> dict[str, object]:
    """The proposal's stored content, and nothing more: its fingerprint is the entry's name."""
    return entry.content()


def _onboarding_proposed(common: MemberCommon, name: str, fields: Fields) -> MemberEntry:
    footprint = Fields(fields.take("footprint", dict))
    proposed = OnboardingProposed(
        **common,
        **_footprint(footprint, null_migrations=True),
        missing=fields.each("missing", _missing),
        readiness=fields.each("readiness", _readiness),
        creates=_to_create(fields.take("creates", dict)) if fields.has("creates") else None,
        unread=fields.each("unread", _unread) if fields.has("unread") else None,
        replaces=Fingerprint(fields.text("replaces")) if fields.has("replaces") else None,
        take_over=take_over_of(fields.anything("take_over")) if fields.has("take_over") else None,
    )
    footprint.end()
    return proposed


def _missing(value: object) -> FeatureMissing:
    held = Fields(value)
    feature = ReadyFor(held.text("feature"))
    missing = Missing(held.text("missing"), AddedBy(held.text("added_by")))
    held.end()
    return feature, missing


def _readiness(value: object) -> FeatureAnswer:
    held = Fields(value)
    answer = ReadyFor(held.text("feature")), CheckAnswer(held.text("answer"))
    held.end()
    return answer


def _to_create(value: object) -> ToCreate:
    held = Fields(value)
    app = held.fields_or_none("app")
    creates = ToCreate(
        app=None if app is None else _app_to_create(app),
        databases=held.each("databases", _database_to_create),
    )
    held.end()
    return creates


def _app_to_create(held: Fields) -> AppToCreate:
    app = AppToCreate(
        branch=held.text("branch"),
        port=held.number("port"),
        cpu_millicores=held.number("cpu_millicores"),
        memory_mib=held.number("memory_mib"),
    )
    held.end()
    return app


def _database_to_create(value: object) -> DatabaseToCreate:
    held = Fields(value)
    database = DatabaseToCreate(
        name=held.text("name"),
        cpu_millicores=held.number("cpu_millicores"),
        memory_mib=held.number("memory_mib"),
    )
    held.end()
    return database


def _unread(value: object) -> FeatureUnread:
    held = Fields(value)
    feature, what = ReadyFor(held.text("feature")), held.text("unread")
    unread = Unread(what, held.text("reason"), held.number_or_none("status"))
    held.end()
    return feature, unread


def _onboarding_answered_body(entry: OnboardingAnswered) -> dict[str, object]:
    """Its fingerprint is the entry's name."""
    return {"answer": entry.answer.value, "reason": entry.reason}


def _onboarding_answered(common: MemberCommon, name: str, fields: Fields) -> MemberEntry:
    return OnboardingAnswered(
        **common,
        fingerprint=Fingerprint(name),
        answer=Answer(fields.text("answer")),
        reason=fields.text_or_none("reason"),
    )


def _directive_set(common: MemberCommon, name: str, fields: Fields) -> MemberEntry:
    """Its kind of change is the row's name, so it has no body."""
    return DirectiveSet(**common, kind=name)


def _version_limit_set_body(entry: VersionLimitSet) -> dict[str, object]:
    return {"below": entry.below}


def _version_limit_set(common: MemberCommon, name: str, fields: Fields) -> MemberEntry:
    """Its dependency is the row's name."""
    return VersionLimitSet(**common, dependency=name, below=fields.text("below"))


def _directive_changed_body(entry: DirectiveChanged) -> dict[str, object]:
    return {"on": entry.on}


def _directive_changed(common: MemberCommon, name: str, fields: Fields) -> MemberEntry:
    """Its kind of change and its number are the row's name, as each change's subject and number
    are."""
    kind, number = subject_and_number(name)
    return DirectiveChanged(**common, kind=kind, number=number, on=fields.take("on", bool))


def _version_limit_changed_body(entry: VersionLimitChanged) -> dict[str, object]:
    return {"below": entry.below}


def _version_limit_changed(common: MemberCommon, name: str, fields: Fields) -> MemberEntry:
    dependency, number = subject_and_number(name)
    return VersionLimitChanged(
        **common, dependency=dependency, number=number, below=fields.text_or_none("below")
    )


def _house_rule_switched_body(entry: HouseRuleSwitched) -> dict[str, object]:
    return {"on": entry.on, "reason": entry.reason}


def _house_rule_switched(common: MemberCommon, name: str, fields: Fields) -> MemberEntry:
    rule, number = subject_and_number(name)
    return HouseRuleSwitched(
        **common,
        rule=int(rule),
        number=number,
        on=fields.take("on", bool),
        reason=fields.text("reason"),
    )


MEMBER_KINDS: dict[type[MemberEntry], Kind[MemberCommon, MemberEntry]] = {
    Reported: Kind(_reported_body, _reported),
    Onboarded: Kind(_onboarded_body, _onboarded),
    OnboardingProposed: Kind(_onboarding_proposed_body, _onboarding_proposed),
    OnboardingAnswered: Kind(_onboarding_answered_body, _onboarding_answered),
    DirectiveSet: Kind(_no_member_body, _directive_set),
    VersionLimitSet: Kind(_version_limit_set_body, _version_limit_set),
    DirectiveChanged: Kind(_directive_changed_body, _directive_changed),
    VersionLimitChanged: Kind(_version_limit_changed_body, _version_limit_changed),
    HouseRuleSwitched: Kind(_house_rule_switched_body, _house_rule_switched),
}
