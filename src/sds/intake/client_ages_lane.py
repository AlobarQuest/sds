"""The lane that tracks the age of each secret SDS uses and doesn't rotate (App Wardens' security
standards; the model's "Secrets"; build quality 2).

For each secret the inventory gives as one whose age is raised (`AGES_RAISED`), it reads when the
secret last changed through the secret store module's reader
(`sds.identity_and_secrets.secret_ages`; rule 26): a client's own at the client's vendor in the
client's other project, which the instance's token only reads, and the Warden's in SDS's own project
for the client. A secret that last changed the rotation age ago or more is failed, and the runner
raises it to the Warden. SDS doesn't rotate it. The age is the instance's `rotation_age`, the same
as for the secrets SDS rotates, at most 90 days (`sds.intake.rotation_settings`). A read that fails,
or a secret the project doesn't hold, is couldn't check, never passed, and the runner raises it as
such; it holds back no other secret's. It reads no value, and no report holds one (rule 23).

It runs at most once every `every`, as house rule 2's lane does, and starts no work.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import AGES_RAISED, CLIENTS_SECRETS
from sds.identity_and_secrets.secret_ages import Changed, ReadsAges, changed_at
from sds.intake.rotation_lane import check_rotation_age
from sds.members_and_directives.people import Client


@dataclass(frozen=True, kw_only=True)
class ClientAgeReport:
    """Passed: younger than the age. Failed: as old or older, with when it last changed. Couldn't
    check: with the reason, which never holds a value."""

    secret: str
    answer: Answer
    changed: datetime | None = None
    reason: str = ""


@dataclass(kw_only=True)
class ClientAgesLane:
    """`ages` reads the client's other project, and `own` SDS's own project for the client."""

    client: Client
    ages: ReadsAges
    own: ReadsAges
    age: timedelta
    every: timedelta
    _last: datetime | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        check_rotation_age(self.age)
        check_rotation_age(self.every)

    def report(self, now: datetime) -> tuple[ClientAgeReport, ...]:
        if self._last is not None and now < self._last + self.every:
            return ()
        self._last = now
        return tuple(self._report(secret, now) for secret in AGES_RAISED)

    def _report(self, secret: str, now: datetime) -> ClientAgeReport:
        if secret not in AGES_RAISED:
            raise ValueError("the lane reads only the ages it raises")
        ages = self.ages if secret in CLIENTS_SECRETS else self.own
        changed = changed_at(ages, self.client, secret)
        if changed.answer is Changed.NOT_THERE:
            reason = "the project it's kept in doesn't hold the secret"
            return ClientAgeReport(secret=secret, answer=Answer.COULDNT_CHECK, reason=reason)
        if changed.answer is not Changed.AT or changed.at is None:
            reason = f"its age: {changed.reason}"
            return ClientAgeReport(secret=secret, answer=Answer.COULDNT_CHECK, reason=reason)
        old = now - changed.at >= self.age
        answer = Answer.FAILED if old else Answer.PASSED
        return ClientAgeReport(secret=secret, answer=answer, changed=changed.at)
