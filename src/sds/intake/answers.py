"""What Intake's doors give back: stored, refused, or couldn't check. Stored may name the work it
started.

No reason repeats what a fact or a request held, nor a request's login token.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn


class Taken(Enum):
    STORED = "stored"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("taken is one of three; compare it with `is`")


class Refusal(Enum):
    """Why a fact, a request, a cancel, a close, a retry, a lift, or an answer is refused. A fact or
    a request sent again is refused again.

    A cancel the client can't make gives `CANT_CANCEL`, and its detail is the reason, from
    `sds.orchestrator.cancelling.CantCancel`. A cancel's refusal can change as the work moves on.
    A close the Warden can't make gives `CANT_CLOSE`, and its detail is the reason, from
    `sds.orchestrator.closing.CantClose`.
    A retry the Warden can't make gives `CANT_RETRY`, and its detail is the reason, from
    `sds.orchestrator.retrying.CantRetry`.
    A lift the Warden can't make gives `CANT_LIFT`, and its detail is the reason, from
    `sds.orchestrator.lift_the_hold.CantLift`.
    An answer the client can't give gives `CANT_ANSWER`, and its detail is the reason, from
    `sds.decide.answering.CantAnswer`.
    An acceptance the client can't give gives `CANT_ACCEPT`, and its detail is the reason, from
    `sds.orchestrator.accepting.CantAccept`.
    An answer to an onboarding gives `NO_ONBOARDING`, `NOT_THE_ONBOARDING`, or
    `ANOTHER_ONBOARDING_ANSWER` (D-174).
    A change to a directive or a version limit gives `NOT_ON_OFFER`, `NOT_A_DEPENDENCY`,
    `NOT_A_RELEASE_VERSION`, or, when the page it was sent from is out of date, `CHANGED_SINCE`.
    The Warden's switch of a house rule gives `CHANGED_SINCE` too, or `ALREADY_SWITCHED`.
    A mark that an exposed credential is rotated gives `NO_EXPOSURE` or `ANOTHER_MARK`.
    A move of a dependency that Make would refuse gives `CANT_UPDATE`, and its detail holds the
    reason, from `sds.modules.toolchain.npm.Refusal`.
    """

    NOT_WHOLE = "it isn't a whole reported fact"
    NOT_A_REQUEST = "it isn't a whole request"
    LOGIN_REFUSED = "its login was refused"
    CANT_BE_KEPT = "the record can't keep what it holds"
    A_SECRET = "it holds a secret's shape"
    NOT_A_MEMBER = "it's about a member that isn't one of the client's"
    A_CONFLICT = "another fact is stored under its name"
    ANOTHER_REQUEST = "another request is stored under its name"
    ANOTHER_WORK = "another work goes by its name"
    CANT_CANCEL = "the client can't cancel the work"
    CANT_CLOSE = "the Warden can't close the work"
    CANT_RETRY = "the Warden can't retry the work"
    CANT_LIFT = "the Warden can't lift the hold"
    NO_SUCH_WORK = "no work goes by its name"
    NOT_AN_ANSWER = "it isn't a whole answer"
    CANT_ANSWER = "the client can't answer the work"
    NOT_THE_VERSION = "its fingerprint isn't the proposal version's"
    ANOTHER_ANSWER = "another answer is stored for its proposal version"
    CANT_ACCEPT = "the client can't accept or not accept the work"
    NOT_A_KIND = "its kind of fact isn't declared"
    NOT_ITS_VALUES = "its values aren't the ones its kind of fact names"
    NOT_BY_A_MODULE = "a fact with a kind is reported by a module"
    A_FACTS_NAME = "its name is kept for the work a reported fact starts"
    NO_ONBOARDING = "no onboarding is proposed for its member"
    NOT_THE_ONBOARDING = "its fingerprint isn't the onboarding proposed last"
    ANOTHER_ONBOARDING_ANSWER = "another answer is stored for its onboarding"
    NOT_ON_OFFER = "its kind of change isn't one a directive is on offer for"
    NOT_A_DEPENDENCY = "its dependency's name isn't in npm's form"
    NOT_A_RELEASE_VERSION = "its version to stay below isn't a release version"
    CHANGED_SINCE = "what it changes has been changed since the page showed it"
    ALREADY_SWITCHED = "the house rule is already switched that way"
    NO_EXPOSURE = "no exposed credential goes by its name"
    CANT_UPDATE = "Make can't update the dependency as the member's manifest writes it"
    ANOTHER_MARK = "another person's mark is stored for the exposed credential"


# The detail of `NOT_A_MEMBER` for a fact about a client whose instance this isn't.
ANOTHER_CLIENT: Final = "it names another client"


@dataclass(frozen=True)
class IntakeAnswer:
    """Refused names its refusal. Refused and couldn't check give a reason; stored gives neither.

    Stored names `work` when what was stored started a work, or found the one it had started: the
    work's name. Otherwise it's None.
    """

    taken: Taken
    refusal: Refusal | None = None
    reason: str = ""
    work: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.taken, Taken):
            raise ValueError(f"not an answer: {type(self.taken).__name__}")
        if (self.taken is Taken.REFUSED) is not isinstance(self.refusal, Refusal):
            raise ValueError("refused, and only refused, names its refusal")
        if (self.taken is Taken.STORED) is bool(self.reason.strip()):
            raise ValueError("stored gives no reason; refused and couldn't check give one")
        if self.work is None:
            return
        if self.taken is not Taken.STORED or type(self.work) is not str or not self.work.strip():
            raise ValueError("only stored names a work, by its name")

    def __bool__(self) -> NoReturn:
        raise TypeError("an answer has three values; compare its `taken` with `is`")


STORED = IntakeAnswer(Taken.STORED)


def started(work: str) -> IntakeAnswer:
    """Stored, and the work it starts is `work`."""
    return IntakeAnswer(Taken.STORED, work=work)


def refused(refusal: Refusal, detail: str = "") -> IntakeAnswer:
    reason = f"{refusal.value}: {detail}" if detail else refusal.value
    return IntakeAnswer(Taken.REFUSED, refusal, reason)


def couldnt_check(reason: str) -> IntakeAnswer:
    return IntakeAnswer(Taken.COULDNT_CHECK, reason=reason)
