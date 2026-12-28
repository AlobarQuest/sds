"""Each read's reply, checked against its closed form, as the caller's own frozen values (rule 30).

Each of the instance's reads gives one JSON object, in the form `sds.instance.web.record_reply`
states, with the keys `sds.instance.web.wire` names. Every key is checked present with its type, and
an unexpected key or a missing one is couldn't check. So is a reply that isn't what was asked for:
a page with another number, or a work or an onboarding by another name.

A page (`page_of`) lists each work by its name, its title, its member, and the person it waits
for, or none, and each onboarding by its member and whether the person may answer it. A work listed
as waiting names a person.

One work's reply (`one_work_of`) holds exactly one of the work, whole, that it couldn't be read, or
an exposed credential. The work's place says whether the person may accept its round, and each
version whether they may answer it, each beside its refusal's name or none; the place also lists the
acts they may do to the work, each one of `wire.ACTS`, and none twice, and each setting changed but
not deployed, by its name, or null for couldn't check. Each entry is checked to be a JSON object and
no further: its columns are the record's, which this area doesn't read. Each version's content must
have exactly a proposal version's parts, and its fingerprint must be the one the caller computes
from that content, `FINGERPRINT_PREFIX` and the SHA-256 of `encoding_of(content)`. Otherwise the
read couldn't check, naming the work and the version's number. The instance gives a place's or a
version's `may_*` as whether its refusal is none, so one that disagrees couldn't check too, naming
the work, and the version's number for a version.

A version holds its content's encoding, and gives its content and its fingerprint from it each
time, so no fingerprint a person types can stand for the one the caller computed.

Each onboarding in the reply (D-174) is checked the same way: its content must have exactly an
onboarding proposed's parts (`sds.members_and_directives.onboarding_proposal.encoding_of`), and
its fingerprint must be the one the caller computes from that content; its answer is null or an
object of exactly its keys, and the client may answer it only while it has none. Otherwise the read
couldn't check, naming the member. An onboarding holds its content's encoding as a version does.

Each exposed credential SDS can't rotate in the reply is checked to have exactly its keys, each of
its type: its notice's name, the secret, the member or null, how many times it was raised, and who
marked it rotated, or null.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType, NoneType
from typing import Any, Final

from sds.identity_and_secrets.values import Fingerprint, fingerprint_of
from sds.instance.web.wire import (
    ACTS,
    ANSWER,
    BY,
    CANCELLED,
    CLIENT,
    CLOSED,
    CONTENT,
    ENTRIES,
    EXPOSURE,
    EXPOSURES,
    FINGERPRINT,
    FINGERPRINT_PREFIX,
    FINISHED,
    MARKED_BY,
    MAY_ACCEPT,
    MAY_ANSWER,
    MAY_DO,
    MEMBER,
    MERGED_BUT_NOT_DEPLOYED,
    NAME,
    NUMBER,
    ONBOARDING,
    ONBOARDINGS,
    PAGE,
    PAGES,
    PLACE,
    REASON,
    REFUSAL,
    ROUND,
    RUNS_WHILE_THE_BRANCH_CATCHES_UP,
    SECRET,
    SETTING_CHANGED_BUT_NOT_DEPLOYED,
    STAGE,
    STOPPED,
    THE_CLIENT,
    THE_WARDEN,
    TITLE,
    TOLD,
    UNREAD,
    VERSIONS,
    WAITING,
    WAITS_FOR,
    WHY,
    WORK,
    WORKS,
)
from sds.members_and_directives.onboarding_proposal import encoding_of as onboarding_encoding_of
from sds.propose.proposal_version import encoding_of

# Each object's keys, and the types its value may have. `int` is never a `bool` here.
type Form = Mapping[str, tuple[type, ...]]
PAGE_FORM: Final[Form] = {
    PAGE: (int,),
    PAGES: (int,),
    WAITING: (list,),
    WORKS: (list,),
    UNREAD: (list,),
    ONBOARDINGS: (list,),
    EXPOSURES: (list,),
}
LISTED_WORK_FORM: Final[Form] = {
    WORK: (str,),
    TITLE: (str,),
    MEMBER: (str, NoneType),
    WAITS_FOR: (str, NoneType),
}
LISTED_ONBOARDING_FORM: Final[Form] = {MEMBER: (str,), MAY_ANSWER: (bool,)}
ONE_WORK_FORM: Final[Form] = {
    WORK: (dict, NoneType),
    UNREAD: (dict, NoneType),
    EXPOSURE: (dict, NoneType),
}
ONE_ONBOARDING_FORM: Final[Form] = {ONBOARDING: (dict,)}
PEOPLE: Final = frozenset({THE_CLIENT, THE_WARDEN})
WORK_FORM: Final[Form] = {
    WORK: (str,),
    TITLE: (str,),
    MEMBER: (dict,),
    ENTRIES: (list,),
    PLACE: (dict, NoneType),
    VERSIONS: (list,),
}
# A work's member: its name is null for the client's instance's own work, which names no member.
MEMBER_FORM: Final[Form] = {CLIENT: (str,), NAME: (str, NoneType)}
PLACE_FORM: Final[Form] = {
    STAGE: (str,),
    ROUND: (int,),
    FINISHED: (bool,),
    STOPPED: (bool,),
    CANCELLED: (bool,),
    CLOSED: (bool,),
    MERGED_BUT_NOT_DEPLOYED: (bool, NoneType),
    SETTING_CHANGED_BUT_NOT_DEPLOYED: (list, NoneType),
    RUNS_WHILE_THE_BRANCH_CATCHES_UP: (str, NoneType),
    MAY_ACCEPT: (bool,),
    REFUSAL: (str, NoneType),
    MAY_DO: (list,),
}
VERSION_FORM: Final[Form] = {
    NUMBER: (int,),
    CONTENT: (dict,),
    FINGERPRINT: (str,),
    MAY_ANSWER: (bool,),
    REFUSAL: (str, NoneType),
}
UNREAD_FORM: Final[Form] = {WORK: (str,), WHY: (str,)}
ONBOARDING_FORM: Final[Form] = {
    MEMBER: (str,),
    CONTENT: (dict,),
    FINGERPRINT: (str,),
    ANSWER: (dict, NoneType),
    MAY_ANSWER: (bool,),
}
EXPOSURE_FORM: Final[Form] = {
    WORK: (str,),
    SECRET: (str,),
    MEMBER: (str, NoneType),
    TOLD: (int,),
    MARKED_BY: (str, NoneType),
}
ONBOARDING_ANSWER_FORM: Final[Form] = {ANSWER: (str,), REASON: (str, NoneType), BY: (str,)}


class NotItsForm(ValueError):
    """The reply isn't in its closed form. The text says where, and never repeats a value."""


@dataclass(frozen=True, kw_only=True)
class Version:
    """A proposal version of `work`, and whether the person may answer it now. When they can't,
    `refusal` names why, as the instance gives it."""

    work: str
    number: int
    encoding: str
    may_answer: bool
    refusal: str | None

    @property
    def content(self) -> dict[str, object]:
        """The stored content, new each time, so changing it changes nothing held."""
        content: dict[str, object] = json.loads(self.encoding)
        return content

    @property
    def fingerprint(self) -> Fingerprint:
        return fingerprint_of(self.encoding)


@dataclass(frozen=True, kw_only=True)
class Place:
    """Where a work stands, and whether the person may accept or not accept its round now. When they
    can't, `refusal` names why, as the instance gives it. `may_do` names the acts they may do to the
    work now, of `wire.ACTS`. `merged_but_not_deployed` is None for couldn't check, and so is
    `setting_changed_but_not_deployed`, which names each such setting.
    `runs_while_the_branch_catches_up` is the commit the app runs after a rollback its default
    branch doesn't hold yet, or None."""

    stage: str
    round: int
    finished: bool
    stopped: bool
    cancelled: bool
    closed: bool
    merged_but_not_deployed: bool | None
    setting_changed_but_not_deployed: tuple[str, ...] | None
    runs_while_the_branch_catches_up: str | None
    may_accept: bool
    refusal: str | None
    may_do: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class Work:
    """`place` is None when the work hasn't entered the flow. Each entry is its row, frozen."""

    work: str
    title: str
    client: str
    member: str | None
    entries: tuple[Mapping[str, object], ...]
    place: Place | None
    versions: tuple[Version, ...]


@dataclass(frozen=True, kw_only=True)
class OnboardingAnswer:
    """The client's answer to an onboarding, as the instance gives it: `answer` is approve or
    refuse, and `by` names the person who gave it."""

    answer: str
    reason: str | None
    by: str


@dataclass(frozen=True, kw_only=True)
class Onboarding:
    """The onboarding proposed last for `member`, the client's answer to it, or None, and whether
    the person may answer it now."""

    member: str
    encoding: str
    answer: OnboardingAnswer | None
    may_answer: bool

    @property
    def content(self) -> dict[str, Any]:
        """The stored content, new each time, so changing it changes nothing held."""
        content: dict[str, Any] = json.loads(self.encoding)
        return content

    @property
    def fingerprint(self) -> Fingerprint:
        return fingerprint_of(self.encoding)


@dataclass(frozen=True, kw_only=True)
class Exposure:
    """An exposed credential SDS can't rotate: its notice's name `work`, the secret by the store's
    name, the member it's for or None, how many times it was raised, and who marked it rotated, or
    None. The person may mark it only while no one has."""

    work: str
    secret: str
    member: str | None
    told: int
    marked_by: str | None


@dataclass(frozen=True, kw_only=True)
class UnreadWork:
    """A work the instance couldn't read, by its name and the `Unreadable` member's name."""

    work: str
    why: str


@dataclass(frozen=True, kw_only=True)
class ListedWork:
    """A work as a page lists it. `title` says what it does. `member` is None for the client's
    instance's own work, and `waits_for` is `wire.THE_CLIENT`, `wire.THE_WARDEN`, or None."""

    work: str
    title: str
    member: str | None
    waits_for: str | None


@dataclass(frozen=True, kw_only=True)
class ListedOnboarding:
    """The onboarding proposed last for `member`, and whether the person may answer it now."""

    member: str
    may_answer: bool


@dataclass(frozen=True, kw_only=True)
class Page:
    """Page `number` of `pages`, newest first. `waiting` is every work that waits for a person,
    whatever page it's listed on. `unread` is each work met that couldn't be read, and `exposures`
    each exposed credential no one marked rotated, and the page's marked ones."""

    number: int
    pages: int
    waiting: tuple[ListedWork, ...]
    works: tuple[ListedWork, ...]
    unread: tuple[UnreadWork, ...]
    onboardings: tuple[ListedOnboarding, ...]
    exposures: tuple[Exposure, ...]


def page_of(reply: object, number: int) -> Page:
    """Page `number`. Raises `NotItsForm` for a reply that isn't in its closed form, or is another
    page."""
    fields = in_form(reply, PAGE_FORM, "the reply")
    if fields[PAGE] != number:
        raise NotItsForm("the reply isn't the page asked for")
    if fields[PAGES] < 1:
        raise NotItsForm("the reply says there are no pages")
    waiting = tuple(_listed(given) for given in fields[WAITING])
    if any(work.waits_for is None for work in waiting):
        raise NotItsForm(f"a work that's {WAITING} waits for no one")
    return Page(
        number=number,
        pages=fields[PAGES],
        waiting=waiting,
        works=tuple(_listed(given) for given in fields[WORKS]),
        unread=tuple(_unread(given) for given in fields[UNREAD]),
        onboardings=tuple(
            ListedOnboarding(**in_form(given, LISTED_ONBOARDING_FORM, "a listed onboarding"))
            for given in fields[ONBOARDINGS]
        ),
        exposures=tuple(_exposure(given) for given in fields[EXPOSURES]),
    )


def one_work_of(reply: object, name: str) -> Work | UnreadWork | Exposure:
    """The work named `name`. Raises `NotItsForm` for a reply that isn't in its closed form, that
    names another work, or that holds a fingerprint that isn't its content's."""
    fields = in_form(reply, ONE_WORK_FORM, "the reply")
    if [given is None for given in fields.values()].count(False) != 1:
        raise NotItsForm("the reply doesn't hold exactly one work")
    found: Work | UnreadWork | Exposure
    if fields[WORK] is not None:
        found = _work(fields[WORK])
    elif fields[UNREAD] is not None:
        found = _unread(fields[UNREAD])
    else:
        found = _exposure(fields[EXPOSURE])
    if found.work != name:
        raise NotItsForm("the reply isn't the work asked for")
    return found


def one_onboarding_of(reply: object, member: str) -> Onboarding:
    """`member`'s onboarding. Raises `NotItsForm` as `one_work_of` does."""
    onboarding = _onboarding(in_form(reply, ONE_ONBOARDING_FORM, "the reply")[ONBOARDING])
    if onboarding.member != member:
        raise NotItsForm("the reply isn't the onboarding asked for")
    return onboarding


def _listed(given: object) -> ListedWork:
    work = ListedWork(**in_form(given, LISTED_WORK_FORM, "a listed work"))
    if work.waits_for is not None and work.waits_for not in PEOPLE:
        raise NotItsForm(f"a listed work's {WAITS_FOR} isn't a person")
    return work


def _unread(given: object) -> UnreadWork:
    return UnreadWork(**in_form(given, UNREAD_FORM, "an unread work"))


def _exposure(given: object) -> Exposure:
    return Exposure(**in_form(given, EXPOSURE_FORM, "an exposed credential"))


def _onboarding(given: object) -> Onboarding:
    fields = in_form(given, ONBOARDING_FORM, "an onboarding")
    where = f"member {fields[MEMBER]}'s onboarding"
    try:
        encoding = onboarding_encoding_of(fields[CONTENT])
    except ValueError:
        # Not swallowed: content without exactly its parts couldn't check, named by where it is.
        raise NotItsForm(f"{where} doesn't hold its parts") from None
    if fields[FINGERPRINT] != FINGERPRINT_PREFIX + fingerprint_of(encoding).sha256:
        raise NotItsForm(f"{where}: its fingerprint isn't its content's")
    given_answer = fields[ANSWER]
    answer = None
    if given_answer is not None:
        answer = OnboardingAnswer(**in_form(given_answer, ONBOARDING_ANSWER_FORM, "an answer"))
    if fields[MAY_ANSWER] is not (answer is None):
        raise NotItsForm(f"{where}: its {MAY_ANSWER} disagrees with its {ANSWER}")
    return Onboarding(
        member=fields[MEMBER], encoding=encoding, answer=answer, may_answer=fields[MAY_ANSWER]
    )


def _work(given: object) -> Work:
    fields = in_form(given, WORK_FORM, "a work")
    member = in_form(fields[MEMBER], MEMBER_FORM, "a work's member")
    place = fields[PLACE]
    return Work(
        work=fields[WORK],
        title=fields[TITLE],
        client=member[CLIENT],
        member=member[NAME],
        entries=tuple(_entry(entry) for entry in fields[ENTRIES]),
        place=None if place is None else _place(fields[WORK], place),
        versions=tuple(_version(fields[WORK], version) for version in fields[VERSIONS]),
    )


def _place(work: str, given: object) -> Place:
    fields = in_form(given, PLACE_FORM, "a work's place")
    _may_agrees(fields, MAY_ACCEPT, f"work {work}'s place")
    may_do = fields[MAY_DO]
    if any(type(act) is not str or act not in ACTS for act in may_do):
        raise NotItsForm(f"work {work}'s place: its {MAY_DO} names what isn't an act")
    if len(set(may_do)) != len(may_do):
        raise NotItsForm(f"work {work}'s place: its {MAY_DO} names an act twice")
    settings = fields[SETTING_CHANGED_BUT_NOT_DEPLOYED]
    if settings is not None:
        if any(type(name) is not str or not name.strip() for name in settings):
            raise NotItsForm(f"work {work}'s place: a setting it lists has no name")
        settings = tuple(settings)
    place: dict[str, Any] = {
        **fields,
        MAY_DO: tuple(may_do),
        SETTING_CHANGED_BUT_NOT_DEPLOYED: settings,
    }
    return Place(**place)


def _entry(given: object) -> Mapping[str, object]:
    if type(given) is not dict:
        raise NotItsForm("an entry isn't a JSON object")
    return MappingProxyType({key: _frozen(value) for key, value in given.items()})


def _version(work: str, given: object) -> Version:
    fields = in_form(given, VERSION_FORM, "a proposal version")
    number = fields[NUMBER]
    try:
        encoding = encoding_of(fields[CONTENT])
    except ValueError:
        # Not swallowed: content without exactly its parts couldn't check, named by where it is.
        raise NotItsForm(f"work {work}'s version {number} doesn't hold its parts") from None
    if fields[FINGERPRINT] != FINGERPRINT_PREFIX + fingerprint_of(encoding).sha256:
        raise NotItsForm(f"work {work}'s version {number}: its fingerprint isn't its content's")
    _may_agrees(fields, MAY_ANSWER, f"work {work}'s version {number}")
    return Version(
        work=work,
        number=number,
        encoding=encoding,
        may_answer=fields[MAY_ANSWER],
        refusal=fields[REFUSAL],
    )


def _may_agrees(fields: Mapping[str, Any], may: str, where: str) -> None:
    """Raises `NotItsForm` when `fields[may]` isn't whether its refusal is none."""
    if fields[may] is not (fields[REFUSAL] is None):
        raise NotItsForm(f"{where}: its {may} disagrees with its {REFUSAL}")


def in_form(given: object, form: Form, what: str) -> dict[str, Any]:
    """`given`, when it's a JSON object with exactly the form's keys, each of one of its types."""
    if type(given) is not dict:
        raise NotItsForm(f"{what} isn't a JSON object")
    if given.keys() != form.keys():
        raise NotItsForm(f"{what} doesn't have exactly its keys")
    for key, types in form.items():
        if type(given[key]) not in types:
            raise NotItsForm(f"{what}'s {key} isn't of its type")
    return given


def _frozen(value: object) -> object:
    """A JSON value with each object read-only and each list a tuple."""
    if type(value) is dict:
        return MappingProxyType({key: _frozen(item) for key, item in value.items()})
    if type(value) is list:
        return tuple(_frozen(item) for item in value)
    return value
