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

from sds.change_manager.pending_sign_ins import OLDEST_SECONDS
from sds.intake.answers import Refusal
from sds.propose.proposal_version import PARTS

_LABELS: Final = {
    "restatement": "What you asked for",
    "what_would_change": "What would change",
    "may_touch": "What it may touch",
    "client": "Client",
    "member": "Member",
    "what_the_client_sees": "What you'll see",
    "breaks_asked_for": "What stops working, as you asked",
    "follow_ups": "What's left for later",
    "kind": "Kind of change",
    "dependency": "Dependency, a piece of outside code the app uses",
    "advisory": "Published security problems it fixes",
    "settings": "Settings it sets",
}
PART_LABELS: Final = MappingProxyType({part: _LABELS[part] for part in PARTS})
# The restatement's label for work a reported fact started, which no one asked for.
WHAT_ITS_FOR: Final = "What this change is for"
ASKED_FOR: Final = "Work you asked for"
NEW_VALUE: Final = "new value:"
AN_EMPTY_VALUE: Final = "an empty value"
VULNERABLE_VERSIONS: Final = "Versions with the problem:"
COVERS_THIS_VERSION: Final = (
    "An answer to this version covers exactly what's shown here, and no other version."
)
AS_STORED: Final = "Everything in it, exactly as SDS stored it:"
FINGERPRINT_SAYS: Final = (
    "A fingerprint is a code worked out from the content. If anything in the content changes, so"
    " does the code, so an approval can't cover anything else."
)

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
        "CouldntRead": "SDS couldn't check whether you can answer this version now.",
    }
)
# What a work names in place of a member when it's the client's instance's own, such as a rotation.
THE_CLIENTS_INSTANCE: Final = "your instance of SDS"
CANT_ANSWER_OTHERWISE: Final = "This version can't be answered now."

CANT_ACCEPT_TEXT: Final = MappingProxyType(
    {
        "ANSWERED": "You've already said whether this result is what you asked for.",
        "CouldntRead": "SDS couldn't check whether you can accept this work now.",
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
        "Your reason is too long, or holds something the record can't keep, so nothing was"
        " recorded."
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
    Refusal.ANOTHER_MARK: "Someone else already marked this credential as rotated.",
}
REFUSED_OTHERWISE: Final = "SDS refused this, so nothing was recorded."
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
IN_A_NEW_TAB: Final = "(opens in a new tab)"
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
TOO_LARGE: Final = (
    "That answer is too long, so nothing was sent. Go back in your browser: what you typed may"
    " still be there to shorten."
)
READ_REFUSED: Final = "SDS refused to show this page. Try again in a few minutes."

# What was typed in a form that wasn't taken, and the way back to the form (`typed_text`).
WHAT_YOU_TYPED: Final = "What you typed"
SIGN_IN_THEN_GO_BACK: Final = (
    "What you typed is still on this page, so keep it open. Sign in with the link below, which"
    " opens in a new tab. Then come back to this page and go back to the form."
)
STILL_HERE: Final = "What you typed is still here. You can go back to the form with it."
SECRET_STILL_HERE: Final = (
    "What you typed is still here, so that you can take the secret out. Go back to the form, change"
    " it, and then send it."
)
BACK_TO_THE_FORM: Final = "Go back to the form"
FILLED_IN: Final = (
    "What you typed is filled in below. Going back to the form sent nothing. Read this page again,"
    " then send the form if you still want to."
)
NO_FORM_NOW: Final = (
    "The form you typed in isn't on this page now. What you typed is here, so that you can copy it."
)

# The sign-in's own pages (`sign_in_routes`).
SIGN_IN_REFUSED: Final = (
    "Your sign-in wasn't accepted. This also happens when a sign-in takes longer than"
    f" {OLDEST_SECONDS // 60} minutes, or when its page is opened a second time. Sign in again."
)
SIGN_IN_COULDNT_CHECK: Final = (
    "SDS couldn't check your sign-in, so it didn't finish. Try again in a few minutes."
)
SIGN_OUT_REFUSED: Final = (
    "This sign-out didn't come from Change Manager's own pages, so nobody was signed out. To sign"
    " out, open Change Manager and use its Sign out button."
)
SIGNED_OUT_NOW: Final = "You're signed out of Change Manager."
LOGIN_SERVICE_NOT_ENDED: Final = (
    "The login service may still be signed in, so signing in again from this browser may not ask"
    " who you are. If other people use this browser, sign out of the login service too."
)
LOGIN_SERVICE_NEXT: Final = (
    "Next, this page takes you to the login service, to sign out there too. SDS can't see whether"
    " that worked, so check what the login service says."
)
TO_THE_LOGIN_SERVICE: Final = "Go to the login service now"

# The pages for an error that no page of its own answers (`error_pages`).
HTTP_ERRORS: Final = MappingProxyType(
    {
        404: (
            "There's no page at this address. It may be mistyped, or from an old link. Start from"
            " one of the links below."
        ),
        405: (
            "This address can't be opened in this way, so nothing was done. Start from one of the"
            " links below."
        ),
    }
)
NOTHING_DONE: Final = (
    "This page couldn't take what was sent to it, so nothing was done. Start from one of the links"
    " below."
)
SERVER_ERROR: Final = (
    "Something went wrong in Change Manager. If you were sending something, SDS can't tell whether"
    " it was recorded: open the page you sent it from again to see. If this happens again, tell App"
    " Wardens, and give them the request's id from the technical detail."
)
REQUEST_ID: Final = "The request's id:"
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
NO_LINK: Final = "It can't be opened as a page, because of the characters in its name."
WAITING: Final = "Waiting for your answer."
WAITING_WORKS: Final = "Works waiting for your answer"
WHERE_IT_STANDS: Final = "Where it stands"
ROLLED_BACK_TO: Final = (
    "This release failed its health check, so SDS put the app back. It runs the version from"
    " before this change."
)
BRANCH_CATCHES_UP: Final = (
    "The app's own code doesn't have this step back yet. SDS releases nothing else for this app"
    " until it does, or until the Warden allows this change to be tried again."
)
MERGED_NOT_LIVE: Final = "When this work was closed, its change was in the app's code but not live."
MERGE_COULDNT_CHECK: Final = (
    "SDS couldn't check whether this work's change was in the app's code when the work was"
    " closed, so it may be there but not live."
)
SETTINGS_NOT_DEPLOYED: Final = (
    "When this work was closed, these settings had a new value that the running app didn't use yet:"
)
SETTINGS_COULDNT_CHECK: Final = (
    "SDS couldn't check whether this work had changed a setting when the work was closed, so one"
    " may have a new value that the running app doesn't use yet."
)
NOT_IN_THE_FLOW: Final = "SDS hasn't started on it yet."
STANDS_AT: Final = "This work is at"
ENDED: Final = "This work has ended."
ENDED_NOT_ACCEPTED: Final = "This work ended because the result wasn't accepted."
ENDED_UNCHANGED: Final = "This work ended with nothing changed."
ROUND: Final = "This is round"
ROUND_SAYS: Final = "A round is one try at making the change."
IS_STOPPED: Final = (
    "SDS stopped this work, because something went wrong, and raised it to the Warden."
)
IS_CANCELLED: Final = "This work was cancelled, so SDS starts no release of it."
IS_CLOSED: Final = "The Warden closed this work, so SDS starts no release of it."
IS_FINISHED: Final = "Nothing is left for SDS to do."
ISNT_FINISHED: Final = "This work hasn't ended."
MAY_HAVE_STEPS_LEFT: Final = "SDS may still have last steps to do for it."
LATEST: Final = "The latest news:"
RUNNING_COMMIT: Final = "the commit the app runs"
A_WORK: Final = "One work isn't shown."
WORKS_NAME: Final = "Its name in the record:"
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
    "The change is made and checked, and it isn't live yet. Accept it if the result is what you"
    " asked for. If you don't accept it, the work ends."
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
ONBOARDINGS: Final = "Onboarding waiting for your answer"
ONBOARDINGS_ANSWERED: Final = "Onboarding you've answered"
ONBOARDING: Final = "Onboarding"
ONBOARDING_ASKED: Final = (
    "SDS asks you to approve this member's footprint, which is everything it needs in order to"
    " run, and the list of what's missing. Nothing here takes effect until you approve both. If"
    " you approved an onboarding for this member before, that one stays in force until then, and"
    " if you refuse this one."
)
ONBOARDING_FOOTPRINT: Final = "Its footprint: everything it needs in order to run"
ONBOARDING_REPLACES: Final = "It replaces the onboarding you approved before."
REPLACED_FINGERPRINT: Final = "Fingerprint of the onboarding it replaces"
COVERS_THIS_ONBOARDING: Final = (
    "An answer covers exactly what's shown here, and no other onboarding."
)
ONBOARDING_CREATES: Final = "What's created once you approve"
NOTHING_CREATED: Final = "Nothing is created."
DATABASE: Final = "Database"
FROM_THE_BRANCH: Final = "from the branch of its code called"
ON_PORT: Final = "answering on port"
WITH_AT_MOST: Final = "with at most"
PROCESSORS: Final = "of a processor's time and"
MEMORY_MIB: Final = "MiB of memory."
COULDNT_BE_READ: Final = "SDS couldn't read"
HTTP_STATUS: Final = "it answered with the code"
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
ANSWERED_BY: Final = "The answer is from"
NO_SUCH_ONBOARDING: Final = "There's no onboarding waiting for that member."
ONBOARDING_CHANGED: Final = (
    "This onboarding changed after you saw it, so your answer wasn't sent. Read it again and"
    " answer."
)
FOOTPRINT_LABELS: Final = MappingProxyType(
    {
        "repository": "Its GitHub repository",
        "resource": "Its repository on the hosting side",
        "npm": "It uses npm, a public source of code",
        "commands": "Commands SDS may run",
        "databases": "Its databases",
        "deploys": "Where it runs",
        "migrations": "Its migrations, which change how its databases are laid out",
    }
)
# What taking over an app that already runs would take.
TAKE_OVER: Final = "The app SDS would take over"
TAKE_OVER_SAID: Final = (
    "This app already runs. If you approve, you let SDS take it over, which means that SDS runs"
    " it from then on. Nothing has changed yet, and the app's data stays where it is."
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
    }
)
KNOWN_BY_ID: Final = "the hosting knows it by the id"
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
DOESNT_DEPLOY: Final = "It doesn't deploy."
APP: Final = "App"
RUNNING_COMMIT_AT: Final = "It says which version it runs at"
HEALTH_AT: Final = "It says whether it works at"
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
EXPOSURES: Final = "Credentials that are exposed, which SDS can't rotate"
EXPOSURES_MARKED: Final = "Credentials that were exposed, and are marked as rotated"
WAS_EXPOSED: Final = "was exposed."
EXPOSED: Final = (
    "is exposed, so someone else may know it. SDS can't replace it. Get a new one from the"
    " service it belongs to, which is called rotating it, then mark it rotated here. Until you do,"
    " SDS raises it again at an interval, and stops nothing."
)
EXPOSED_THE_WARDENS: Final = (
    "is exposed, so someone else may know it. It's one of SDS's own for you, and only App Wardens"
    " can rotate it, which means replacing it with a new one. App Wardens is told each time this"
    " is raised. Mark it rotated here once App Wardens says it is. Until then, SDS raises it again"
    " at an interval, and stops nothing."
)
EXPOSED_FOR: Final = "for the member"
TIMES_RAISED: Final = "Times raised"
MARK_ROTATED: Final = "Mark it rotated"
MARKED_BY: Final = "Marked rotated by"
NO_SUCH_EXPOSURE: Final = "There's no exposed credential by that name."


def still_here(refusal: Refusal | None) -> str:
    """What a page says about the text it kept, by why the form was refused."""
    return SECRET_STILL_HERE if refusal is Refusal.A_SECRET else STILL_HERE
