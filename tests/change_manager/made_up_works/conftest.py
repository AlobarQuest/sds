"""The works, exposed credentials, and onboardings of a made-up bakery, for the pages of
`tests/change_manager/made_up_pages/`.

Each work is a `Story`, told entry by entry onto an in-memory record, which refuses what the real
one refuses. The proposal versions for work a fact starts are the ones SDS's own texts give, and the
onboardings are the record's samples.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from sds.identity_and_secrets.inventory import CHANGE_MANAGER_CREDENTIAL, LANDLORD_CREDENTIAL
from sds.intake.fact_texts import FACT_TEXTS
from sds.intake.kinds_of_fact import (
    APP_DOWN,
    BACKUP_DUE,
    KINDS_OF_FACT,
    NPM_KNOWN_VULNERABILITY,
    NPM_NEWER_VERSION,
)
from sds.intake.rotation import rotation_work
from sds.intake.something_happened import facts_work
from sds.make.candidate import Candidate
from sds.members_and_directives.kinds_of_change import (
    BACKUP,
    RESTART,
    ROTATION,
    SECURITY_PATCH,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModelCall, ModuleCall, PersonCall, Reply
from sds.orchestrator.entries import (
    Accepted,
    AcceptedByCheck,
    Answer,
    Answered,
    Called,
    CameToTheWarden,
    Cancelled,
    CaseForTheWarden,
    Closed,
    DraftTried,
    Expired,
    Happened,
    Held,
    Made,
    Moved,
    NotAccepted,
    Outcome,
    Proposed,
    Reminded,
    Replied,
    Requested,
    SecretToRotate,
    StageLine,
    Stopped,
    Stuck,
    WhyRotate,
)
from sds.orchestrator.exposures import Exposed, MarkedRotated, ToldOfExposure, exposure_work
from sds.orchestrator.kind_of_work import (
    APPROVED_BY,
    DOOR,
    WHY_PROPOSE_ENDS_THE_WORK,
    Approval,
    Door,
    WhyProposeEndsTheWork,
)
from sds.orchestrator.stages import ORDER, Stage
from sds.propose.from_a_fact import version_from_a_fact
from sds.propose.proposal_version import ProposalVersion, fingerprint
from sds.propose.refusals import Refusal as DraftRefusal
from sds.propose.rotation import version_for_a_rotation
from sds.propose.setting_value import SettingValue
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.record.member_entries import MemberName, Reported
from sds.record.samples import (
    about_member,
    onboarding_correction,
    onboarding_proposed,
    take_overs_proposed,
    with_every_part,
)

BAKERY = Client("Example Bakery", "a made-up login")
SHOP, BLOG, STOCK, MENU, ORDERS, TILL = (
    "bakery-shop",
    "bakery-blog",
    "bakery-stock",
    "bakery-menu",
    "bakery-orders",
    "bakery-till",
)
PEOPLES = Portfolio(BAKERY, [Member(n, BAKERY) for n in (SHOP, BLOG, STOCK, MENU, ORDERS, TILL)])

OWNER = Actor(ActorKind.PERSON_AT_THE_CLIENT, "the-bakery-owner")
WARDEN = Actor(ActorKind.WARDEN, "the Warden")
SDS = Actor(ActorKind.INSTANCE, "instance-made-up")
MODEL = Actor(ActorKind.MODEL, "model-made-up")
NPM = Actor(ActorKind.MODULE, "the npm registry module")

BEGAN = datetime(2026, 12, 1, 8, 30, tzinfo=UTC)
STEP = timedelta(minutes=7)
BEFORE, MERGED = "7" * 40, "8" * 40
MODULES = {
    "github": Actor(ActorKind.MODULE, "github"),
    "health": Actor(ActorKind.MODULE, "health"),
    "running-commit": Actor(ActorKind.MODULE, "running-commit"),
    "secret-store": Actor(ActorKind.MODULE, "secret-store"),
}
A_PAGE_REQUEST = "Please add a page that lists the invoices we haven't been paid for yet."
A_PAGE = ProposalVersion(
    restatement="Add a page that lists every unpaid invoice.",
    what_would_change="The app gets a new page, Unpaid invoices, and a link to it in the menu.",
    may_touch=WhatItMayTouch(
        (
            (ItemKind.FILE_PATH, "app/pages/unpaid-invoices.js"),
            (ItemKind.FILE_PATH, "app/menu.js"),
            (ItemKind.SETTING, "INVOICES_ON_A_PAGE"),
            (ItemKind.SETTING, "INVOICE_CURRENCY"),
            (ItemKind.DATABASE, "bakery-orders-db"),
        )
    ),
    client=BAKERY.name,
    member=ORDERS,
    what_the_client_sees="A new link, Unpaid invoices, in the menu, and the page it opens.",
    breaks_asked_for=("The old page of all invoices goes away.",),
    follow_ups=("Add a button that emails a reminder to the customer.",),
    settings=(SettingValue(name="INVOICES_ON_A_PAGE", value="50"),),
)


class Story:
    """One made-up work, told entry by entry, each a few minutes after the one before."""

    def __init__(self, record, member, began=BEGAN):
        self.record, self.member, self.now = record, member, began
        self.stage, self.round, self.work = Stage.INTAKE, 1, ""
        self.version: Any = None
        self.versions = 0

    def add(self, entry_kind, /, by=SDS, **parts):
        self.now += STEP
        place = {"work": self.work, "stage": self.stage, "round": self.round}
        self.record.add(entry_kind(**place, by=by, at=self.now, **parts))
        return self

    def moves(self, stage, round=None):
        self.stage, self.round = stage, round or self.round
        return self.add(Moved)

    def line(self, *facts, outcome=Outcome.DONE):
        """The stage's line. Its text is as technical as the real ones."""
        said = f"{self.stage.value} says {outcome.value}, at commit {MERGED}"
        return self.add(StageLine, outcome=outcome, line=said, facts=facts)

    def asks(self, module, name, reply: str | None = "{}"):
        self.add(Called, call=ModuleCall(name=name, ask='{"ask": true}', module=module))
        if reply is None:
            return self
        by = MODULES[module]
        return self.add(Replied, by=by, call_name=name, reply=Reply(by, reply))

    def asked_for(self, name, text=A_PAGE_REQUEST):
        self.work = name
        self.add(Requested, by=OWNER, text=text, client=BAKERY.name, member=self.member)
        return self.moves(Stage.INTAKE).line(DOOR.said(Door.SOMEONE_ASKED)).moves(Stage.PROPOSE)

    def happens(self, kind_of_fact, change, fact, **values):
        """Work a fact starts, with the version SDS's own texts give."""
        name = MemberName(client=BAKERY.name, name=self.member)
        self.work = facts_work(name, fact)
        parts = {"client": BAKERY.name, "member": self.member, "fact": fact, "kind": change.name}
        self.add(Happened, by=NPM, **parts)
        happened = self.record.kept[-1]
        reported = Reported(
            member=name,
            fact=fact,
            happened="it happened",
            by=NPM,
            at=self.now,
            kind=kind_of_fact.name,
            values=tuple(values.items()),
        )
        self.version = version_from_a_fact(happened, (reported,), KINDS_OF_FACT, FACT_TEXTS)
        assert isinstance(self.version, ProposalVersion), self.version
        self.moves(Stage.INTAKE).line(DOOR.said(Door.SOMETHING_HAPPENED))
        return self.moves(Stage.PROPOSE)

    def update(self, dependency, old, new, change=WITHIN_ITS_MAJOR_VERSION):
        fact = f"npm {dependency} {old} to {new}"
        values = {"dependency": dependency, "locked": old, "latest": new}
        return self.happens(NPM_NEWER_VERSION, change, fact, **values)

    def rotates(self, secret, why):
        self.work = rotation_work(BAKERY.name, f"{secret} {why.name}")
        parts = {"client": BAKERY.name, "secret": secret, "why": why, "fact": "made up"}
        self.add(SecretToRotate, by=MODULES["secret-store"], kind=ROTATION.name, **parts)
        self.version = version_for_a_rotation(self.record.kept[-1])
        self.moves(Stage.INTAKE).line(DOOR.said(Door.SOMETHING_HAPPENED))
        return self.moves(Stage.PROPOSE)

    def proposes(self, version=None, by=NPM):
        self.version = version or self.version
        self.versions += 1
        self.add(Proposed, by=by, number=self.versions, version=self.version)
        return self.line().moves(Stage.DECIDE)

    def asks_the_client(self):
        ask = PersonCall(name="approval", ask="Answer.", of=ActorKind.PERSON_AT_THE_CLIENT)
        return self.add(Called, call=ask)

    def answered(self, answer=Answer.APPROVE, reason=None):
        self.asks_the_client()
        given = {"number": self.versions, "fingerprint": fingerprint(self.version)}
        return self.add(Answered, by=OWNER, answer=answer, reason=reason, **given)

    def approved(self, by=Approval.THE_CLIENT):
        if by is Approval.THE_CLIENT:
            self.answered()
        return self.line(APPROVED_BY.said(by)).moves(Stage.MAKE)

    def made(self):
        self.asks("github", "head").asks("secret-store", "launch")
        self.add(Made, by=MODULES["github"], candidate=Candidate(commit=MERGED, base=BEFORE))
        return self.line().moves(Stage.VERIFY)

    def verified(self):
        self.asks("github", "checks").line()
        return self

    def released(self):
        self.asks("github", "merge").asks("secret-store", "deploy")
        return self.asks("running-commit", "read").line().moves(Stage.WATCH_AND_REPORT)

    def ends(self):
        """Each stage from here on needs nothing, as after a refusal."""
        for stage in ORDER[ORDER.index(self.stage) :]:
            if stage is not self.stage:
                self.moves(stage)
            self.line(outcome=Outcome.NOTHING_NEEDED)
        return self


def on_its_way(record):
    """A work at each stage, by the name of its page."""

    def a_page(name, version=A_PAGE):
        return Story(record, ORDERS).asked_for(name).proposes(version, by=MODEL)

    def accepted(name):
        story = a_page(name).approved().made().verified().moves(Stage.RELEASE)
        return story.add(Accepted, by=OWNER)

    def updated(member, dependency, old, new):
        story = Story(record, member).update(dependency, old, new).proposes()
        story.approved(Approval.A_DIRECTIVE).made().verified().moves(Stage.RELEASE)
        return story.add(AcceptedByCheck)

    draft = Story(record, SHOP).asked_for("a-photo", "Show a photo beside each cake.")
    draft.add(Called, call=ModelCall(name="draft a proposal", ask="Draft."))
    draft.add(DraftTried, by=MODEL, number=1, cost=3, reason=DraftRefusal.NOT_A_DRAFT)
    major = Story(record, SHOP).update("next", "15.1.2", "16.0.0", TO_A_NEW_MAJOR_VERSION)
    waiting = a_page("invoices-waiting").asks_the_client().add(Reminded, number=1)
    at_make = a_page("invoices-being-made").approved().asks("github", "head", None)
    at_verify = Story(record, BLOG).update("marked", "17.0.1", "17.0.4").proposes()
    at_verify.approved(Approval.A_DIRECTIVE).made().asks("github", "checks", None)
    return {
        "at-intake": Story(record, SHOP).asked_for("just-asked", "Make the logo bigger."),
        "at-propose": draft,
        "waiting-for-an-answer-to-an-update": major.proposes().asks_the_client(),
        "waiting-for-an-answer-to-a-request": waiting,
        "at-make": at_make,
        "at-verify": at_verify,
        "waiting-for-acceptance": a_page("invoices-to-accept").approved().made().verified(),
        "at-release": accepted("invoices-going-live").asks("github", "merge", None),
        "at-watch-and-report": updated(BLOG, "sharp", "0.33.5", "0.34.1").released(),
    }


def on_its_own(record):
    """Work a house rule covers, by the name of its page."""
    patch = Story(record, SHOP).happens(
        NPM_KNOWN_VULNERABILITY,
        SECURITY_PATCH,
        "npm lodash 4.17.20 advisories 1096302, 4.17.21",
        dependency="lodash",
        installed="4.17.20",
        advisories="1096302",
        vulnerable="<4.17.21",
        fixed="4.17.21",
    )
    restart = Story(record, TILL).happens(APP_DOWN, RESTART, "app till down", app="till-app")
    backup = Story(record, ORDERS)
    backup.happens(BACKUP_DUE, BACKUP, "backup due", databases="bakery-orders-db, bakery-users-db")
    age = Story(record, None).rotates(CHANGE_MANAGER_CREDENTIAL, WhyRotate.PAST_ITS_AGE)
    stories = {"patch": patch, "restart": restart, "backup": backup, "rotation": age}
    for story in stories.values():
        story.proposes().line(APPROVED_BY.said(Approval.A_HOUSE_RULE)).moves(Stage.MAKE)
    patch.made().verified().moves(Stage.RELEASE).add(AcceptedByCheck).released().line()
    for story in (restart, backup, age):
        story.line().moves(Stage.VERIFY).line().moves(Stage.RELEASE)
        story.asks("secret-store", "act").line().moves(Stage.WATCH_AND_REPORT).line()
    return {f"finished-{name}": story for name, story in stories.items()}


def not_as_planned(record):
    """Work that ended early, or that waits for the Warden, by the name of its page."""

    def a_page(name):
        return Story(record, ORDERS).asked_for(name).proposes(A_PAGE, by=MODEL)

    def released(dependency):
        story = Story(record, SHOP).update(dependency, "2.0.0", "2.1.0").proposes()
        story.approved(Approval.A_DIRECTIVE).made().verified().moves(Stage.RELEASE)
        return story.add(AcceptedByCheck)

    refused = a_page("invoices-refused").answered(Answer.REFUSE, "We do this on paper now.")
    expired = a_page("invoices-expired").asks_the_client().add(Reminded, number=1)
    expired.add(Expired, number=1, fingerprint=fingerprint(A_PAGE))
    turned_down = a_page("invoices-not-accepted").approved().made().verified()
    turned_down.moves(Stage.RELEASE).add(NotAccepted, by=OWNER, reason="The totals are wrong.")
    stuck = released("axios")
    stuck.asks("github", "merge", "refused").add(Stuck, call_name="merge")
    stopped = a_page("invoices-stopped").approved().asks("github", "head", "no")
    stopped.add(Stopped, reason=f"the reply at {BEFORE} was refused")
    held = released("dayjs").released().asks("health", "health", "down")
    held.asks("secret-store", "roll back").add(Held, commit=BEFORE)
    still = a_page("invoices-held").approved().made().verified().moves(Stage.RELEASE)
    still.add(Accepted, by=OWNER).released().asks("health", "health", "down")
    still.add(Held, commit=None)
    vague = Story(record, SHOP).asked_for("make-it-nice", "Make it nicer.")
    vague.add(CameToTheWarden, by=MODEL, case=CaseForTheWarden.TOO_VAGUE)
    closed = Story(record, SHOP).asked_for("a-new-app", "Build us an app for our suppliers.")
    closed.add(CameToTheWarden, by=MODEL, case=CaseForTheWarden.NOT_OFFERED)
    again = a_page("invoices-round-2").approved().made()
    again.line(outcome=Outcome.FAILED).moves(Stage.MAKE, 2)
    limit = Story(record, SHOP).update("eslint", "9.1.0", "9.2.0")
    why = WHY_PROPOSE_ENDS_THE_WORK.said(WhyProposeEndsTheWork.THE_CLIENTS_VERSION_LIMIT)
    limit.line(why, outcome=Outcome.NOTHING_NEEDED).moves(Stage.DECIDE)
    return {
        "refused": refused.ends(),
        "expired": expired.ends(),
        "not-accepted": turned_down.line(outcome=Outcome.NOTHING_NEEDED),
        "stuck": stuck,
        "stopped": stopped,
        "held-and-rolled-back": held,
        "held-with-nothing-rolled-back": still,
        "with-the-warden": vague,
        "closed-by-the-warden": closed.add(Closed, by=WARDEN),
        "cancelled-by-the-client": a_page("invoices-cancelled").add(Cancelled, by=OWNER),
        "in-its-second-round": again,
        "ended-by-a-version-limit": limit.ends(),
    }


def exposes(record):
    """Two exposed credentials the client hasn't marked, one App Wardens' to rotate, and one that's
    marked."""
    for secret, member, marked in (
        ("payments_api_key", SHOP, False),
        (LANDLORD_CREDENTIAL, None, False),
        ("newsletter_api_key", BLOG, True),
    ):
        fact = f"{secret} found in a log"
        place = {"work": exposure_work(BAKERY.name, fact), "stage": Stage.INTAKE, "round": 1}
        parts = {"client": BAKERY.name, "secret": secret, "fact": fact, "member": member}
        by = MODULES["secret-store"]
        record.add(Exposed(**place, by=by, at=BEGAN, **parts))
        record.add(ToldOfExposure(**place, by=SDS, at=BEGAN, number=1, warden=True))
        if marked:
            record.add(MarkedRotated(**place, by=OWNER, at=BEGAN + STEP))


def refused(member):
    """The client's refusal of an onboarding, after the one it answers."""
    entries: list[Any] = list(with_every_part("unused", member))
    refusal = entries[-1]
    proposals = [each for each in entries if hasattr(each, "creates")]
    [answered] = [each for each in proposals if each.fingerprint == refusal.fingerprint]
    return answered, refusal


def onboards(member_record):
    """Each onboarding in the record's samples, for a member of its own, by its page's name; one
    member is onboarded, with directives and version limits; and one couldn't be read."""

    def of(member):
        return MemberName(client=BAKERY.name, name=member)

    given = {
        "proposed": (BLOG, (onboarding_proposed(of(BLOG)),)),
        "that-creates-and-replaces": (STOCK, (onboarding_correction(of(STOCK)),)),
        "that-takes-over": (MENU, take_overs_proposed(of(MENU))[:1]),
        "with-parts-that-couldnt-be-checked": (TILL, take_overs_proposed(of(TILL))[1:]),
        "approved": (SHOP, about_member(of(SHOP))),
        "refused": (ORDERS, refused(of(ORDERS))),
    }
    for _member, entries in given.values():
        for entry in entries:
            member_record.add(entry)
    return {name: member for name, (member, _entries) in given.items()}
