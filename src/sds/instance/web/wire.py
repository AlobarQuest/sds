"""The names on the wire between Change Manager and its instance, in one home (build quality 1).

The instance's paths (`sds.instance.web.arriving`, `client_paths`, and `record_reply`) and Change
Manager's caller (`sds.change_manager.caller`) both import them. This module pulls in nothing but
the standard library and the answers Intake gives, so the caller can import it without the
instance's web framework, the record, Decide, or the orchestrator.

- The headers: Change Manager's credential in `CREDENTIAL_HEADER`, and the login token in
  `Authorization` with the `BEARER` scheme, in any case.
- The paths: the client's reads (`CLIENTS_READS`), each a `GET`: a page of the works, one work, one
  onboarding, and what's in force for each member; the Warden's reads (`WARDENS_READS`), whose
  replies have the same forms; `ANSWERS` (add an answer to a proposal version, the client's
  acceptance of a round, told apart by `ROUND`, the client's change to a directive or a version
  limit, told apart by `DIRECTIVE` or `VERSION_LIMIT`, the client's answer to an onboarding
  proposed, told apart by `MEMBER`, or the client's mark that an exposed credential is rotated, told
  apart by `EXPOSURE`), and `REQUESTS` (add a request), with the fields each POST takes; and the
  acts on one work: the client's cancel (`CANCELS`), and the Warden's close (`CLOSES`), retry
  (`RETRIES`), and lift (`LIFTS`); and the Warden's switch of a house rule for a member
  (`SWITCHES`).
- What a read is asked for, one query parameter each: `PAGE`, which `page_number` reads on both
  sides, `WORK`, and `MEMBER`. The read of what's in force is asked for with none.
- The statuses: each answer's own (`STATUSES`), and `CREDENTIAL_REFUSED` when the credential
  doesn't open the paths.
- The keys of an answer's reply (`TAKEN`, `REFUSAL`) and of the reads' replies, as
  `sds.instance.web.record_reply` states them. A page of works lists each by its name, its title,
  which says what it does (`TITLE`), its member, and the person it waits for (`WAITS_FOR`). One
  work, whole, holds its title too, and its versions, each saying
  whether the client may answer it (`MAY_ANSWER`), and its place, saying whether the client may
  accept its round (`MAY_ACCEPT`), each beside a `REFUSAL`, and which acts the person who reads it
  may do to the work now (`MAY_DO`), each by its name in `ACTS`. A work's place also says whether
  its record says it was merged but not deployed (`MERGED_BUT_NOT_DEPLOYED`), and names each
  setting changed but not deployed (`SETTING_CHANGED_BUT_NOT_DEPLOYED`), each with null for couldn't
  check, and the commit the app runs while its default branch catches up with a rollback
  (`RUNS_WHILE_THE_BRANCH_CATCHES_UP`), or null when it doesn't. An onboarding is the one proposed
  last for its member, with its content, its fingerprint, the client's answer to it or null, and
  whether the client may answer it. An exposed credential SDS can't rotate gives its notice's name,
  the secret, the member or null, how many times it was raised, and who marked it rotated, or null.
  What's in force (`MEMBERS`) is each onboarded member with its `PARTS`, null when they couldn't be
  read: its directives, its version limits, removed ones included, each with how many changes it
  has had, and the house rules switched off for it. The Warden's read gives, in place of the last,
  each house rule that can be switched, with its newest switch's time and reason, which the
  client's never gives.
"""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from sds.intake.answers import Taken

CREDENTIAL_HEADER: Final = "X-Change-Manager-Credential"
BEARER: Final = "bearer"


@dataclass(frozen=True)
class ReadPaths:
    """One person's reads: a page of the works, one work, one onboarding, and what's in force for
    each member: its directives, its version limits, and its switched-off house rules."""

    page: str
    work: str
    onboarding: str
    parts: str


RECORD: Final = "/record"
WARDENS_RECORD: Final = "/warden/record"
CLIENTS_READS: Final = ReadPaths(
    RECORD, f"{RECORD}/work", f"{RECORD}/onboarding", f"{RECORD}/parts"
)
WARDENS_READS: Final = ReadPaths(
    WARDENS_RECORD,
    f"{WARDENS_RECORD}/work",
    f"{WARDENS_RECORD}/onboarding",
    f"{WARDENS_RECORD}/parts",
)
ANSWERS: Final = "/answers"
REQUESTS: Final = "/requests"
CANCELS: Final = "/cancels"
CLOSES: Final = "/closes"
RETRIES: Final = "/retries"
LIFTS: Final = "/lifts"
SWITCHES: Final = "/switches"

STATUSES: Final = MappingProxyType(
    {Taken.STORED: 200, Taken.REFUSED: 400, Taken.COULDNT_CHECK: 503}
)
CREDENTIAL_REFUSED: Final = 403

# An answer's fields, and the two choices it may give: `sds.orchestrator.entries.Answer`'s values.
WORK: Final = "work"
NUMBER: Final = "number"
FINGERPRINT: Final = "fingerprint"
ANSWER: Final = "answer"
REASON: Final = "reason"
ANSWER_FIELDS: Final = frozenset({WORK, NUMBER, FINGERPRINT, ANSWER, REASON})
APPROVE: Final = "approve"
REFUSE: Final = "refuse"
FINGERPRINT_PREFIX: Final = "sha256:"

# An acceptance's fields, told from an answer's by `ROUND`, and the two choices it may give:
# `sds.release.add_an_acceptance.Acceptance`'s values (D-132).
ROUND: Final = "round"
ACCEPTANCE_FIELDS: Final = frozenset({WORK, ROUND, ANSWER, REASON})
ACCEPT: Final = "accept"
NOT_ACCEPT: Final = "not_accept"

# The client's answer to an onboarding proposed, told from the others by `MEMBER` (D-174). Its
# choices are an answer's.
MEMBER: Final = "member"
ONBOARDING_ANSWER_FIELDS: Final = frozenset({MEMBER, FINGERPRINT, ANSWER, REASON})

# The client's mark that an exposed credential SDS can't rotate is rotated, told from the others by
# `EXPOSURE`, the notice's name. Its one choice is `ROTATED`.
EXPOSURE: Final = "exposure"
EXPOSURE_FIELDS: Final = frozenset({EXPOSURE, ANSWER})
ROTATED: Final = "rotated"

# The client's change to a directive or a version limit, told from the others by `DIRECTIVE`, the
# kind of change's name, or `VERSION_LIMIT`, the dependency's name. Its choices are `SET` and
# `REMOVE`, and a limit that's set gives `BELOW`, the version to stay below. `CHANGES` is how many
# changes the page showed that its subject had had, fewer than `MOST_CHANGES`.
DIRECTIVE: Final = "directive"
VERSION_LIMIT: Final = "version_limit"
BELOW: Final = "below"
CHANGES: Final = "changes"
DIRECTIVE_FIELDS: Final = frozenset({MEMBER, DIRECTIVE, ANSWER, CHANGES})
VERSION_LIMIT_FIELDS: Final = frozenset({MEMBER, VERSION_LIMIT, ANSWER, BELOW, CHANGES})
SET: Final = "set"
REMOVE: Final = "remove"
MOST_CHANGES: Final = 1_000_000_000

# The Warden's switch of a house rule for a member: `HOUSE_RULE` is its number, `ON` true or false,
# `REASON` at most `MOST_REASON_BYTES` of UTF-8, and `CHANGES` how many switches of the rule the
# page showed.
HOUSE_RULE: Final = "house_rule"
ON: Final = "on"
SWITCH_FIELDS: Final = frozenset({MEMBER, HOUSE_RULE, ON, REASON, CHANGES})
MOST_REASON_BYTES: Final = 2_000

# A request's fields.
NAME: Final = "name"
TEXT: Final = "text"
REQUEST_FIELDS: Final = frozenset({NAME, TEXT, MEMBER})

# The fields of an act on one work. A retry and a lift name the round the person saw.
CANCEL_FIELDS: Final = frozenset({WORK})
CLOSE_FIELDS: Final = frozenset({WORK})
RETRY_FIELDS: Final = frozenset({WORK, ROUND})
LIFT_FIELDS: Final = frozenset({WORK, ROUND})

# An answer's reply.
TAKEN: Final = "taken"
REFUSAL: Final = "refusal"

# The most digits a page's number has: more pages than a record fills, and a number the database
# can count to.
MOST_PAGE_DIGITS: Final = 9


def page_number(given: list[str]) -> int | None:
    """The page asked for, from each value `PAGE` arrived with: one whole number from 1, in ASCII
    digits with no leading zero. None for anything else."""
    if len(given) != 1 or len(given[0]) > MOST_PAGE_DIGITS:
        return None
    [digits] = given
    if not (digits.isascii() and digits.isdigit()) or digits.startswith("0"):
        return None
    return int(digits)


# A page's reply: `PAGE` and `PAGES`, the page's `WORKS`, all that's `WAITING`, `UNREAD`,
# `ONBOARDINGS`, and `EXPOSURES`. A work there is `WORK`, `MEMBER`, and `WAITS_FOR`: null, or one of
# the two people, `sds.record.work_pages.WaitsFor`'s values.
# What the work does, in plain words, beside its name.
TITLE: Final = "title"
PAGE: Final = "page"
PAGES: Final = "pages"
WAITING: Final = "waiting"
WAITS_FOR: Final = "waits_for"
THE_CLIENT: Final = "the client"
THE_WARDEN: Final = "the Warden"
# One work's reply is `WORK`, `UNREAD`, and `EXPOSURE`, and one onboarding's is `ONBOARDING`.
ONBOARDING: Final = "onboarding"

# The parts of the reads' replies. `WORK`, `ROUND`, `MEMBER`, `NAME`, `NUMBER`, `FINGERPRINT`, and
# `REFUSAL` are the preceding ones.
WORKS: Final = "works"
UNREAD: Final = "unread"
WHY: Final = "why"
CLIENT: Final = "client"
ENTRIES: Final = "entries"
PLACE: Final = "place"
VERSIONS: Final = "versions"
CONTENT: Final = "content"
MAY_ANSWER: Final = "may_answer"
MAY_ACCEPT: Final = "may_accept"
# The acts on a work, by name: the client's cancel, and the Warden's three.
MAY_DO: Final = "may_do"
CANCEL: Final = "cancel"
CLOSE: Final = "close"
RETRY: Final = "retry"
LIFT: Final = "lift"
ACTS: Final = frozenset({CANCEL, CLOSE, RETRY, LIFT})
STAGE: Final = "stage"
FINISHED: Final = "finished"
STOPPED: Final = "stopped"
CANCELLED: Final = "cancelled"
CLOSED: Final = "closed"
MERGED_BUT_NOT_DEPLOYED: Final = "merged_but_not_deployed"
RUNS_WHILE_THE_BRANCH_CATCHES_UP: Final = "runs_while_the_branch_catches_up"
SETTING_CHANGED_BUT_NOT_DEPLOYED: Final = "setting_changed_but_not_deployed"
# An onboarding: `MEMBER`, `CONTENT`, `FINGERPRINT`, `ANSWER`, and `MAY_ANSWER`. Its answer is null,
# or `ANSWER`, `REASON`, and `BY`, the name of the person who gave it. A page lists it by `MEMBER`
# and `MAY_ANSWER` alone.
ONBOARDINGS: Final = "onboardings"
BY: Final = "by"
# What's in force: `MEMBERS`, each `MEMBER` and `PARTS`, null for one that couldn't be read. Its
# parts are `DIRECTIVES`, each `DIRECTIVE`, `ON`, `CHANGES`, and `ON_OFFER`; `VERSION_LIMITS`, each
# `VERSION_LIMIT`, `BELOW` (null for a removed one), and `CHANGES`; and, for the client,
# `HOUSE_RULES_OFF`, the numbers of those the Warden switched off, or, for the Warden,
# `HOUSE_RULES`, each that can be switched: `HOUSE_RULE`, `ON`, `CHANGES`, and its newest switch's
# `AT` and `REASON`, both null for one never switched.
MEMBERS: Final = "members"
PARTS: Final = "parts"
DIRECTIVES: Final = "directives"
ON_OFFER: Final = "on_offer"
VERSION_LIMITS: Final = "version_limits"
HOUSE_RULES_OFF: Final = "house_rules_off"
HOUSE_RULES: Final = "house_rules"
AT: Final = "at"
# An exposed credential: `WORK`, `SECRET`, `MEMBER` (null for none), `TOLD` (how many
# times it was raised), and `MARKED_BY` (the name of the person who marked it rotated, or null).
EXPOSURES: Final = "exposures"
SECRET: Final = "secret"
TOLD: Final = "told"
MARKED_BY: Final = "marked_by"
