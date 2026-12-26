"""The fixed text Change Manager's pages show, in one home (build quality 1; Code Brain 8).

A page never shows a refusal's name, a reason, or an exception: each is mapped to fixed text here,
and a name the map doesn't hold gets fixed text too.

- `PART_LABELS`: a label for each of a proposal version's parts, in `PARTS` order.
- `CANT_ANSWER_TEXT`: why a version can't be answered now, by the name the read gives: a
  `sds.decide.answering.CantAnswer` member's, or `CouldntRead`. Those live in areas Change Manager
  doesn't load, so they're held here by name, and a test holds the names to theirs.
- `CANT_ACCEPT_TEXT`: why a round can't be accepted now, by the name the read gives, held the same
  way, only for a round already answered and a fact that couldn't be read. `CANT_ACCEPT_NOT_SHOWN`
  holds the rest, for which the page shows nothing: work SDS's check accepts, work not at Release's
  gate, a rebuilt round SDS's check accepted as the same change, and a rebuilt round whose Verify
  line doesn't say whether the change is the same have no section. A test holds the two to every
  `CantAccept` name and `CouldntRead`.
- `UNREAD_TEXT`: why a work couldn't be read, by its `sds.record.read_the_record.Unreadable`
  member's name, held the same way.
- `FOOTPRINT_LABELS`, `ADDED_BY_TEXT`, `READINESS_TEXT`, and `ONBOARDING_ANSWERED_TEXT`: an
  onboarding's page's labels and plain words, by the names and values its content and answer hold
  (`sds.members_and_directives.onboarding_proposal`, D-174). `TAKE_OVER_LABELS`, `STORAGE_TEXT`,
  and `BACKUP_TEXT` are the same for what it takes over. A value the map doesn't hold is shown
  as it is.
- `REFUSED`: for each of Intake's `Refusal` members, built by going through them all, so no new
  member falls through, the page's status and its text: 403 for a refused login, 409 for the rest.
"""

from types import MappingProxyType
from typing import Final

from sds.intake.answers import Refusal
from sds.propose.proposal_version import PARTS

_LABELS: Final = {
    "restatement": "What you asked for",
    "what_would_change": "What would change",
    "may_touch": "What it may touch",
    "client": "Client",
    "member": "Member",
    "what_the_client_sees": "What you'll see",
    "breaks_asked_for": "Breaks you asked for",
    "follow_ups": "Follow-ups",
    "kind": "Kind of change",
    "dependency": "Dependency",
    "advisory": "Advisory it fixes",
    "settings": "Settings it sets",
}
PART_LABELS: Final = MappingProxyType({part: _LABELS[part] for part in PARTS})

CANT_ANSWER_TEXT: Final = MappingProxyType(
    {
        "NOT_ASKED": "SDS hasn't asked you to answer this version.",
        "NOT_AT_DECIDE": "This work isn't waiting for a decision.",
        "DECIDED": "This work has its decision already.",
        "EXPIRED": "This version wasn't answered in time, so it expired and the work ended.",
        "FINISHED": "This work is finished.",
        "STOPPED": "This work is stopped.",
        "CANCELLED": "This work is cancelled.",
        "NO_SUCH_VERSION": "This version isn't one SDS asked about.",
        "ANSWERED": "This version has your answer already.",
        "CouldntRead": "Whether you can answer this version couldn't be checked.",
    }
)
# What a work names in place of a member when it's the client's instance's own, such as a rotation.
THE_CLIENTS_INSTANCE: Final = "your instance of SDS"
CANT_ANSWER_OTHERWISE: Final = "This version can't be answered now."

CANT_ACCEPT_TEXT: Final = MappingProxyType(
    {
        "ANSWERED": "This round has your answer already.",
        "CouldntRead": "Whether you can accept this work couldn't be checked.",
    }
)
CANT_ACCEPT_NOT_SHOWN: Final = frozenset(
    {
        "NOT_ASKED_FOR",
        "STOPPED",
        "CANCELLED",
        "CLOSED",
        "FINISHED",
        "NOT_WAITING",
        "NOT_THIS_ROUND",
        "ACCEPTED_AS_THE_SAME_CHANGE",
        "REBUILT_CHANGE_UNSAID",
    }
)

UNREAD_TEXT: Final = MappingProxyType(
    {
        "ENTRIES": "Its history couldn't be read.",
        "FIRST_ENTRY": "How it started couldn't be read.",
        "NOT_SHOWN": "It can't be shown here.",
    }
)
UNREAD_OTHERWISE: Final = "It couldn't be read."

_REFUSED_TEXT: Final = {
    Refusal.LOGIN_REFUSED: "Your sign-in wasn't accepted. Sign in again.",
    Refusal.A_SECRET: (
        "Your reason has the shape of a secret, so nothing was recorded. Answer again without it."
    ),
    Refusal.CANT_BE_KEPT: (
        "Your reason holds something the record can't keep, so nothing was recorded."
    ),
    Refusal.NO_SUCH_WORK: "That work isn't one of yours.",
    Refusal.NOT_AN_ANSWER: "That wasn't a whole answer, so nothing was recorded.",
    Refusal.CANT_ANSWER: "This version can't be answered now.",
    Refusal.NOT_THE_VERSION: "This version changed after you saw it. Read it again and answer.",
    Refusal.ANOTHER_ANSWER: "This version has an answer already.",
    Refusal.CANT_ACCEPT: "This work can't be accepted now, so nothing was recorded.",
    Refusal.NO_ONBOARDING: "There's no onboarding waiting for that member.",
    Refusal.NOT_THE_ONBOARDING: (
        "This onboarding changed after you saw it. Read it again and answer."
    ),
    Refusal.ANOTHER_ONBOARDING_ANSWER: "This onboarding has an answer already.",
    Refusal.NO_EXPOSURE: "There's no exposed credential by that name.",
    Refusal.ANOTHER_MARK: "Someone else marked this credential rotated already.",
}
REFUSED_OTHERWISE: Final = "The instance refused this, so nothing was recorded."
REFUSED: Final = MappingProxyType(
    {
        refusal: (
            403 if refusal is Refusal.LOGIN_REFUSED else 409,
            _REFUSED_TEXT.get(refusal, REFUSED_OTHERWISE),
        )
        for refusal in Refusal
    }
)

TITLE: Final = "Change Manager"
SIGN_IN: Final = "Sign in"
SIGN_OUT: Final = "Sign out"
SIGNED_OUT: Final = "Sign in to see your works and answer what's waiting for you."
NOT_SIGNED_IN: Final = "You aren't signed in, or your sign-in has ended."
LOGIN_ENDED: Final = "Your sign-in wasn't accepted, so it has ended."
COULDNT_READ: Final = "Your works couldn't be read. Try again in a few minutes."
# What follows it when what was refused is something the person sent. An earlier send of the same
# form may have been stored, so it's said of this one.
NOTHING_RECORDED: Final = "Nothing was recorded this time."
CANT_TELL: Final = (
    "SDS couldn't tell whether your answer was recorded. Open the page you answered from again to"
    " see whether it's there."
)
NO_SUCH_WORK: Final = "There's no such work among yours."
NO_SUCH_VERSION: Final = "There's no such proposal version for this work."
VERSION_CHANGED: Final = (
    "This version changed after you saw it, so your answer wasn't sent. Read it again and answer."
)
ANOTHER_ORIGIN: Final = "This request didn't come from Change Manager's own pages."
NOT_A_FORM: Final = "That wasn't an answer form, so nothing was sent."
TOO_LARGE: Final = "That answer is too long, so nothing was sent."
YOUR_WORKS: Final = "Your works"
NO_WORKS: Final = "You have no works."
NO_WORKS_ON_THIS_PAGE: Final = "No work on this page could be listed."
ALL_WORKS: Final = "All your works, newest first"
PAGE: Final = "Page"
PAGE_OF: Final = "of"
NEWER: Final = "Newer works"
OLDER: Final = "Older works"
NO_SUCH_PAGE: Final = "There's no such page of works."
WORK_COULDNT_BE_READ: Final = "This work couldn't be read."
UNREAD_WORKS: Final = "Works that couldn't be read"
NO_LINK: Final = "Its name can't be opened as a page."
WAITING: Final = "Waiting for your answer."
WAITING_WORKS: Final = "Works waiting for your answer"
WHERE_IT_STANDS: Final = "Where it stands"
ROLLED_BACK_TO: Final = (
    "This release failed its health check, so SDS put the app back. It runs the version from before"
    " this change:"
)
BRANCH_CATCHES_UP: Final = (
    "The app's default branch doesn't have the rollback yet. SDS releases nothing else for this app"
    " until it does, or until the Warden lifts the hold on this change."
)
MERGED_NOT_LIVE: Final = "When this work was closed, its change was merged but not live."
MERGE_COULDNT_CHECK: Final = (
    "SDS couldn't check whether this work's change was merged when the work was closed, so it may"
    " be merged but not live."
)
SETTINGS_NOT_DEPLOYED: Final = (
    "When this work was closed, these settings were changed but not deployed:"
)
SETTINGS_COULDNT_CHECK: Final = (
    "SDS couldn't check whether this work had changed a setting when the work was closed, so one"
    " may be changed but not deployed."
)
NOT_IN_THE_FLOW: Final = "It hasn't reached a stage yet."
WHAT_HAPPENED: Final = "What happened"
NOTHING_HAPPENED: Final = "Nothing yet."
VERSIONS: Final = "Proposal versions"
VERSION: Final = "Proposal version"
NO_VERSIONS: Final = "No proposal version yet."
FINGERPRINT: Final = "Fingerprint"
YOUR_ANSWER: Final = "Your answer"
APPROVE: Final = "Approve"
REFUSE: Final = "Refuse"
REASON: Final = "Reason (optional)"
SEND: Final = "Send your answer"
BACK: Final = "Back to your works"
ACCEPTANCE_HEADING: Final = "Is this what you asked for?"
ACCEPTANCE_ASKED: Final = (
    "Accept this round if the result is what you asked for. If you don't accept it, the work ends."
)
ACCEPT: Final = "Accept"
NOT_ACCEPT: Final = "Don't accept"
MOVED_ON: Final = "The work moved on after you saw it, so nothing was sent. Read it again."

# The Warden's pages.
WARDENS_TITLE: Final = "The client's work"
WARDENS_SIGN_IN: Final = "Sign in as the Warden"
WARDENS_SIGNED_OUT: Final = "Sign in as the Warden to see all of this client's work."
WARDENS_NO_WORKS: Final = "The client has no works."
WARDENS_COULDNT_READ: Final = "The client's work couldn't be read. Try again in a few minutes."
WARDENS_LOGIN_ENDED: Final = "The Warden's sign-in wasn't accepted, so it has ended."
WARDENS_REFUSED: Final = "The instance refused this read."
WARDENS_WAITING: Final = "Work waiting for a person"
WARDENS_ALL_WORKS: Final = "All the client's works, newest first"
WAITS_FOR_THE_CLIENT: Final = "Waiting for the client."
WAITS_FOR_THE_WARDEN: Final = "Waiting for the Warden."
WARDENS_NO_SUCH_WORK: Final = "The client has no such work."
WARDENS_NO_SUCH_ONBOARDING: Final = "No onboarding is proposed for that member."
WARDENS_BACK: Final = "Back to the client's work"
WARDENS_THE_INSTANCE: Final = "the client's instance of SDS"

# An onboarding's page (D-174).
ONBOARDINGS: Final = "Onboarding waiting for you"
ONBOARDING: Final = "Onboarding"
ONBOARDING_ASKED: Final = (
    "SDS asks you to approve this member's footprint and the list of what's missing. Nothing here"
    " takes effect until you approve both. If you approved an onboarding for this member before,"
    " that one stays in force until then, and if you refuse this one."
)
ONBOARDING_FOOTPRINT: Final = "What the member needs to run"
ONBOARDING_REPLACES: Final = "It replaces the onboarding you approved before, whose fingerprint is"
ONBOARDING_CREATES: Final = "What's created once you approve"
NOTHING_CREATED: Final = "Nothing is created."
DATABASE: Final = "Database"
FROM_THE_BRANCH: Final = "from the branch"
ON_PORT: Final = "on port"
WITH_AT_MOST: Final = "with at most"
CPU_MILLICORES: Final = "thousandths of a CPU and"
MEMORY_MIB: Final = "MiB of memory."
COULDNT_BE_READ: Final = "SDS couldn't read"
HTTP_STATUS: Final = "HTTP status"
ONBOARDING_MISSING: Final = "What's missing"
NOTHING_MISSING: Final = "Nothing is missing."
ONBOARDING_READINESS: Final = "Each feature's readiness"
NO_READINESS: Final = "No feature's readiness was checked."
ON_ONCE_APPROVED: Final = "It's on once you approve."
ON_ONCE_TAKEN_OVER: Final = (
    "It's on once SDS has taken the app over. Until then, it stays as it is now."
)
OFF_ONCE_APPROVED: Final = "It's off."
NOT_BACKED_UP: Final = "Not backed up, since SDS didn't create it and hasn't taken it over"
NOT_BACKED_UP_ONCE_TAKEN_OVER: Final = (
    "Not backed up once SDS has taken the app over, since its backup isn't proven to restore"
)
ONBOARDING_YOUR_ANSWER: Final = "Your answer"
ANSWERED_BY: Final = "Answered by"
NO_SUCH_ONBOARDING: Final = "There's no onboarding waiting for that member."
ONBOARDING_CHANGED: Final = (
    "This onboarding changed after you saw it, so your answer wasn't sent. Read it again and"
    " answer."
)
FOOTPRINT_LABELS: Final = MappingProxyType(
    {
        "repository": "Its GitHub repository",
        "resource": "Its repository on the hosting side",
        "npm": "It uses npm",
        "commands": "Commands SDS may run",
        "databases": "Its databases",
        "deploys": "Where it runs",
        "migrations": "Its migrations",
    }
)
# What taking over an app that already runs would take.
TAKE_OVER: Final = "The app SDS would take over"
TAKE_OVER_SAID: Final = (
    "This app already runs. If you approve, you let SDS take it over. Nothing has changed yet, and"
    " the app's data stays where it is."
)
EXISTING_ARE_TAKEN_OVER: Final = (
    "An app or a database listed here as one that exists is one SDS would take over."
)
STORAGE_NOT_BACKED_UP: Final = (
    "SDS's backups are of the app's databases alone. They don't cover its storage, such as uploaded"
    " files."
)
TAKE_OVER_LABELS: Final = MappingProxyType(
    {
        "app": "The app",
        "source": "Where its code comes from",
        "domains": "Its domains",
        "settings": "Its settings, by name only",
        "storage": "Its storage",
        "databases": "Its databases SDS would take over",
        "other_database_hosts": "Other databases its settings point to, which SDS wouldn't take",
        "list_fingerprint": "Fingerprint of the whole list, as SDS keeps it",
    }
)
HOSTINGS_ID: Final = "at the hosting:"
STORAGE_TEXT: Final = MappingProxyType({"volume": "Volume", "file": "File", "folder": "Folder"})
SEEN_AT: Final = "which the app sees at"
ON_THE_SERVER_AT: Final = "on the server at"
VERSION_OF_IT: Final = "Version"
BACKUP_TEXT: Final = MappingProxyType(
    {
        "passed": "Its backup was restored in a test, and every table had all its rows.",
        "failed": "Its backup failed a test restore:",
        "couldn't check": "Whether its backup restores couldn't be checked:",
    }
)
NAMED_BY: Final = "named by"
COULDNT_BE_CHECKED: Final = "Couldn't be checked"
HOSTS_COULDNT_BE_CHECKED: Final = "Couldn't be checked, since the app's settings couldn't be read."
SETTINGS_UNCHECKED: Final = "Which database these settings point to, if any, couldn't be checked"
YES: Final = "Yes"
NO: Final = "No"
NONE: Final = "None"
DOESNT_DEPLOY: Final = "It doesn't deploy."
APP: Final = "App"
RUNNING_COMMIT_AT: Final = "It reports its running commit at"
HEALTH_AT: Final = "Its health is at"
MIGRATION_COMMAND: Final = "Command"
MIGRATIONS_IN: Final = "in"
MIGRATIONS_ON: Final = "on"
ADDED_BY_TEXT: Final = MappingProxyType(
    {
        "onboarding creates it": "Onboarding creates it.",
        "added outside SDS": "It's added outside SDS.",
    }
)
READINESS_TEXT: Final = MappingProxyType(
    {"passed": "Ready", "failed": "Not ready", "couldn't check": "Couldn't be checked"}
)
ONBOARDING_ANSWERED_TEXT: Final = MappingProxyType(
    {"approve": "You approved this onboarding.", "refuse": "You refused this onboarding."}
)
WARDENS_ONBOARDINGS: Final = "Onboardings"
WARDENS_NO_ONBOARDINGS: Final = "No onboarding is proposed."
WARDENS_ONBOARDING_ANSWERED_TEXT: Final = MappingProxyType(
    {"approve": "The client approved this onboarding.", "refuse": "The client refused it."}
)
WARDENS_NOT_ANSWERED: Final = "The client hasn't answered it."

# An exposed credential SDS can't rotate (rule 24).
EXPOSURES: Final = "Exposed credentials SDS can't rotate"
EXPOSED: Final = (
    "is exposed. SDS can't rotate it: rotate it at its vendor, then mark it rotated here. Until"
    " you do, SDS raises it again at an interval, and stops nothing."
)
EXPOSED_THE_WARDENS: Final = (
    "is exposed. It's one of SDS's own for you, and only App Wardens can rotate it: App Wardens is"
    " told each time this is raised. Mark it rotated here once App Wardens says it is. Until then,"
    " SDS raises it again at an interval, and stops nothing."
)
EXPOSED_FOR: Final = "for the member"
TIMES_RAISED: Final = "Times raised"
MARK_ROTATED: Final = "Mark it rotated"
MARKED_BY: Final = "Marked rotated by"
NO_SUCH_EXPOSURE: Final = "There's no exposed credential by that name."
