"""The reads' replies: what `sds.record.read_the_record` and `sds.record.onboardings` give, each as
one JSON object with its own closed form.

A page (`page_reply`) is a summary, with only what the list shows. `page` is its number, and `pages`
how many there are. `works` lists the page's works, newest first, and `waiting` every work that
waits for a person, on whatever page it's listed: each by its name, its title, its member's name
(null for the instance's own work, such as a rotation of its secret), and whom it waits for, or
null. `unread` lists each work that couldn't be read, by its name and why: the `Unreadable` member's
name. Its error goes only in the read route's log line. `onboardings` lists each member with an
onboarding proposed, and whether the client may answer it. `exposures` lists exposed credentials SDS
can't rotate: every one the client hasn't marked, and the page's marked ones.

One work (`work_reply`) is one of three, the others null: `work`, the work, whole; `unread`, as a
page gives it; or `exposure`, an exposed credential. The work whole is its name, its title,
its member (`client` and `name`, null for the instance's own), its entries, where it stands, and its
proposal versions. The title says in plain words what the work does (`sds.record.work_title`).

- Each entry is its row, as `sds.record.rows.row_of` gives it, with `at` in ISO 8601 with its zone,
  and without an ID or a value's fingerprint of a secret in the store
  (`sds.instance.web.never_shown`).
- Where a work stands is its stage, its round, whether it's finished, stopped, cancelled, or closed,
  and whether the client may accept or not accept the round it stands in, as
  `sds.orchestrator.accepting.refusal_to_accept` judges it (D-132). When the client can't, `refusal`
  names the `CantAccept` member, or `CouldntRead`. `may_do` lists the acts the person who reads the
  work may do to it now, as `sds.instance.web.may_do` judges them. It also says whether the record
  says the work was merged but not deployed, as `sds.release.not_deployed` judges it, and lists the
  name of each setting changed but not deployed, as `sds.release.settings_not_deployed` judges it
  (D-160), each with null for couldn't check. Neither gives a setting's value. It gives the commit
  the app runs while its default branch catches up with a rollback, as
  `sds.watch_and_report.catching_up` reads it, or null when it doesn't. A work that hasn't entered
  the flow has a null place. Its entries say the rest.
- Each version gives its number, its content, its fingerprint as `sha256:<hex>`, and whether the
  client may answer it now. When the client can't, `refusal` names the `CantAnswer` member, or
  `CouldntRead`.

One onboarding (`onboarding_reply`) is `onboarding`: the member's name, its onboarding proposed last
as its stored content (`sds.members_and_directives.onboarding_proposal`, D-174), its fingerprint as
`sha256:<hex>`, the client's answer to it, or null, and whether the client may answer it: only while
it has no answer. An answer gives approve or refuse, its reason or null, and the name of the person
who gave it.

What's in force (`parts_reply`) is `members`: each onboarded member's name and its `parts`, null for
one whose record couldn't be read. The parts are each directive by its kind of change, whether it's
on, how many changes it has had, and whether it's on offer; each version limit by its dependency,
the version to stay below, null for a removed one, and how many changes it has had; and the numbers
of the house rules the Warden switched off. The Warden's gives, in place of those numbers, each
house rule that can be switched: whether it's on in the member's record, how many switches it has
had, and the newest one's time, in ISO 8601 with its zone, and reason, both null for one never
switched. The client's never gives a reason.

An exposed credential is its notice's name, the secret by the store's name, the member it's for or
null, how many times it was raised, and the name of the person who marked it rotated, or null.

`CouldntRead` is named by its class name alone, since its reason can repeat what the record holds.
"""

from typing import Any

from sds.decide.answering import CantAnswer
from sds.instance.web.may_do import MayDo
from sds.instance.web.never_shown import rows_shown
from sds.instance.web.wire import (
    ANSWER,
    AT,
    BELOW,
    BY,
    CANCELLED,
    CHANGES,
    CLIENT,
    CLOSED,
    CONTENT,
    DIRECTIVE,
    DIRECTIVES,
    ENTRIES,
    EXPOSURE,
    EXPOSURES,
    FINGERPRINT,
    FINISHED,
    HOUSE_RULE,
    HOUSE_RULES,
    HOUSE_RULES_OFF,
    MARKED_BY,
    MAY_ACCEPT,
    MAY_ANSWER,
    MAY_DO,
    MEMBER,
    MEMBERS,
    MERGED_BUT_NOT_DEPLOYED,
    NAME,
    NUMBER,
    ON,
    ON_OFFER,
    ONBOARDING,
    ONBOARDINGS,
    PAGE,
    PAGES,
    PARTS,
    PLACE,
    REASON,
    REFUSAL,
    ROUND,
    RUNS_WHILE_THE_BRANCH_CATCHES_UP,
    SECRET,
    SETTING_CHANGED_BUT_NOT_DEPLOYED,
    STAGE,
    STOPPED,
    TITLE,
    TOLD,
    UNREAD,
    VERSION_LIMIT,
    VERSION_LIMITS,
    VERSIONS,
    WAITING,
    WAITS_FOR,
    WHY,
    WORK,
    WORKS,
)
from sds.orchestrator.accepting import CantAccept, refusal_to_accept
from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import Entry
from sds.orchestrator.place import Place
from sds.record.onboardings import ShownOnboarding
from sds.record.parts_in_force import ShownParts, ShownRule, UnreadParts
from sds.record.read_the_record import (
    ListedWork,
    RecordPage,
    Shown,
    ShownExposure,
    ShownInstancesWork,
    ShownVersion,
    ShownWork,
    UnreadWork,
)
from sds.record.work_title import title_of
from sds.release.not_deployed import merged_but_not_deployed
from sds.release.settings_not_deployed import settings_set_but_not_deployed
from sds.watch_and_report.catching_up import catching_up


def page_reply(page: RecordPage, onboardings: tuple[ShownOnboarding, ...]) -> dict[str, Any]:
    return {
        PAGE: page.number,
        PAGES: page.pages,
        WAITING: [_listed(work) for work in page.waiting],
        WORKS: [_listed(work) for work in page.works],
        UNREAD: [_unread(work) for work in page.unread],
        ONBOARDINGS: [
            {MEMBER: each.proposed.member.name, MAY_ANSWER: each.answer is None}
            for each in onboardings
        ],
        EXPOSURES: [_exposure(shown) for shown in page.exposures],
    }


def work_reply(work: Shown | UnreadWork, may_do: MayDo) -> dict[str, Any]:
    """`may_do` says what the person who reads it may do. Raises what `row_of` raises for an entry
    that can't be put in a row."""
    return {
        WORK: _work(work, may_do) if isinstance(work, (ShownWork, ShownInstancesWork)) else None,
        UNREAD: _unread(work) if isinstance(work, UnreadWork) else None,
        EXPOSURE: _exposure(work) if isinstance(work, ShownExposure) else None,
    }


def onboarding_reply(onboarding: ShownOnboarding) -> dict[str, Any]:
    return {ONBOARDING: _onboarding(onboarding)}


def parts_reply(members: tuple[ShownParts | UnreadParts, ...], *, switches: bool) -> dict[str, Any]:
    """`switches` gives each house rule's switch, for the Warden, in place of those that are off."""
    return {
        MEMBERS: [
            {
                MEMBER: each.member,
                PARTS: None if isinstance(each, UnreadParts) else _parts(each, switches),
            }
            for each in members
        ]
    }


def _parts(parts: ShownParts, switches: bool) -> dict[str, object]:
    rules: dict[str, object] = (
        {HOUSE_RULES: [_rule(each) for each in parts.rules]}
        if switches
        else {HOUSE_RULES_OFF: [each.rule for each in parts.rules if not each.on]}
    )
    return {
        DIRECTIVES: [
            {DIRECTIVE: each.kind, ON: each.on, CHANGES: each.changes, ON_OFFER: each.on_offer}
            for each in parts.directives
        ],
        VERSION_LIMITS: [
            {VERSION_LIMIT: each.dependency, BELOW: each.below, CHANGES: each.changes}
            for each in parts.limits
        ],
        **rules,
    }


def _rule(rule: ShownRule) -> dict[str, object]:
    return {
        HOUSE_RULE: rule.rule,
        ON: rule.on,
        CHANGES: rule.changes,
        AT: None if rule.at is None else rule.at.isoformat(),
        REASON: rule.reason,
    }


def _listed(work: ListedWork) -> dict[str, object]:
    waits_for = None if work.waits_for is None else work.waits_for.value
    return {WORK: work.work, TITLE: work.title, MEMBER: work.member, WAITS_FOR: waits_for}


def _unread(work: UnreadWork) -> dict[str, object]:
    return {WORK: work.work, WHY: work.why.name}


def _exposure(shown: ShownExposure) -> dict[str, object]:
    exposed, marked = shown.exposure.exposed, shown.exposure.marked
    return {
        WORK: shown.work,
        SECRET: exposed.secret,
        MEMBER: exposed.member,
        TOLD: len(shown.exposure.told),
        MARKED_BY: None if marked is None else marked.by.name,
    }


def _onboarding(onboarding: ShownOnboarding) -> dict[str, object]:
    proposed, answer = onboarding.proposed, onboarding.answer
    return {
        MEMBER: proposed.member.name,
        CONTENT: proposed.content(),
        FINGERPRINT: str(proposed.fingerprint),
        ANSWER: None
        if answer is None
        else {ANSWER: answer.answer.value, REASON: answer.reason, BY: answer.by.name},
        MAY_ANSWER: answer is None,
    }


def _work(work: ShownWork | ShownInstancesWork, may_do: MayDo) -> dict[str, Any]:
    if isinstance(work, ShownWork):
        member = {CLIENT: work.member.client, NAME: work.member.name}
    else:
        member = {CLIENT: work.client, NAME: None}
    return {
        WORK: work.work,
        TITLE: title_of(work.entries),
        MEMBER: member,
        ENTRIES: rows_shown(work.entries),
        PLACE: _place(work.place, work.entries, may_do),
        VERSIONS: [_version(version) for version in work.versions],
    }


def _place(
    place: Place | None, entries: tuple[Entry, ...], may_do: MayDo
) -> dict[str, object] | None:
    if place is None:
        return None
    refusal = refusal_to_accept(place)
    return {
        STAGE: place.stage.value,
        ROUND: place.round,
        FINISHED: place.finished,
        STOPPED: place.stopped is not None,
        CANCELLED: place.cancelled is not None,
        CLOSED: place.closed_by_the_warden,
        MERGED_BUT_NOT_DEPLOYED: merged_but_not_deployed(place, entries),
        SETTING_CHANGED_BUT_NOT_DEPLOYED: _settings_changed(place, entries),
        RUNS_WHILE_THE_BRANCH_CATCHES_UP: catching_up(place, entries),
        MAY_ACCEPT: refusal is None,
        REFUSAL: _refusal_name(refusal),
        MAY_DO: list(may_do(place, entries)),
    }


def _settings_changed(place: Place, entries: tuple[Entry, ...]) -> list[str] | None:
    settings = settings_set_but_not_deployed(place, entries)
    return None if settings is None else list(settings)


def _version(version: ShownVersion) -> dict[str, object]:
    refusal = version.refusal
    return {
        NUMBER: version.number,
        CONTENT: version.content,
        FINGERPRINT: str(version.fingerprint),
        MAY_ANSWER: refusal is None,
        REFUSAL: _refusal_name(refusal),
    }


def _refusal_name(refusal: CantAnswer | CantAccept | CouldntRead | None) -> str | None:
    if refusal is None:
        return None
    if isinstance(refusal, CouldntRead):
        return CouldntRead.__name__
    return refusal.name
