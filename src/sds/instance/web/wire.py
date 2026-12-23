"""The names on the wire between Change Manager and its instance, in one home (build quality 1).

The instance's paths (`sds.instance.web.arriving`, `client_paths`, and `record_reply`) and Change
Manager's caller (`sds.change_manager.caller`) both import them. This module pulls in nothing but
the standard library and the answers Intake gives, so the caller can import it without the
instance's web framework, the record, Decide, or the orchestrator.

- The headers: Change Manager's credential in `CREDENTIAL_HEADER`, and the login token in
  `Authorization` with the `BEARER` scheme, in any case.
- The paths: `RECORD` (read), `ANSWERS` (add an answer to a proposal version, the client's
  acceptance of a round, told apart by `ROUND`, the client's answer to an onboarding proposed,
  told apart by `MEMBER`, or the client's mark that an exposed credential is rotated, told apart by
  `EXPOSURE`), and `REQUESTS` (add a request), with the fields each POST takes; and
  `WARDENS_RECORD`, the Warden's read, whose reply is the read's.
- The statuses: each answer's own (`STATUSES`), and `CREDENTIAL_REFUSED` when the credential
  doesn't open the paths.
- The keys of an answer's reply (`TAKEN`, `REFUSAL`) and of the read's reply, as
  `sds.instance.web.record_reply` states it: a version says whether the client may answer it
  (`MAY_ANSWER`), and a work's place whether the client may accept its round (`MAY_ACCEPT`), each
  beside a `REFUSAL`. A work's place also says whether its record says it was merged but not
  deployed (`MERGED_BUT_NOT_DEPLOYED`), and whether a setting was changed but not deployed
  (`SETTING_CHANGED_BUT_NOT_DEPLOYED`), each with null for couldn't check, and the commit the app
  runs while its default branch catches up with a rollback (`RUNS_WHILE_THE_BRANCH_CATCHES_UP`), or
  null when it doesn't. The read also gives the
  client's onboardings (`ONBOARDINGS`): each member's onboarding proposed last, with its content,
  its fingerprint, the client's answer to it or null, and whether the client may answer it. And it
  gives each exposed credential SDS can't rotate (`EXPOSURES`): its notice's name, the secret, the
  member or null, how many times it was raised, and who marked it rotated, or null.
"""

from types import MappingProxyType
from typing import Final

from sds.intake.answers import Taken

CREDENTIAL_HEADER: Final = "X-Change-Manager-Credential"
BEARER: Final = "bearer"

RECORD: Final = "/record"
ANSWERS: Final = "/answers"
REQUESTS: Final = "/requests"
WARDENS_RECORD: Final = "/warden/record"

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

# A request's fields.
NAME: Final = "name"
TEXT: Final = "text"
REQUEST_FIELDS: Final = frozenset({NAME, TEXT, MEMBER})

# An answer's reply.
TAKEN: Final = "taken"
REFUSAL: Final = "refusal"

# The read's reply. `WORK`, `ROUND`, `MEMBER`, `NAME`, `NUMBER`, `FINGERPRINT`, and `REFUSAL` are
# the preceding ones.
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
STAGE: Final = "stage"
FINISHED: Final = "finished"
STOPPED: Final = "stopped"
CANCELLED: Final = "cancelled"
CLOSED: Final = "closed"
MERGED_BUT_NOT_DEPLOYED: Final = "merged_but_not_deployed"
RUNS_WHILE_THE_BRANCH_CATCHES_UP: Final = "runs_while_the_branch_catches_up"
SETTING_CHANGED_BUT_NOT_DEPLOYED: Final = "setting_changed_but_not_deployed"
# An onboarding in the read: `MEMBER`, `CONTENT`, `FINGERPRINT`, `ANSWER`, and `MAY_ANSWER`. Its
# answer is null, or `ANSWER`, `REASON`, and `BY`, the name of the person who gave it.
ONBOARDINGS: Final = "onboardings"
BY: Final = "by"
# An exposed credential in the read: `WORK`, `SECRET`, `MEMBER` (null for none), `TOLD` (how many
# times it was raised), and `MARKED_BY` (the name of the person who marked it rotated, or null).
EXPOSURES: Final = "exposures"
SECRET: Final = "secret"
TOLD: Final = "told"
MARKED_BY: Final = "marked_by"
