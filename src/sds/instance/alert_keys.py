"""The keys and severities of the alerts the instance sends: the one place they're made (build
quality 1).

alert-hub takes a key of 1 to 200 of `[A-Za-z0-9._:/-]`, and refuses one that looks like a time or
a counter, such as a run of four digits (`sds.modules.alert_hub.alert`). The instance's name, a
work's, a member's, and a dependency's can hold other characters, so each goes into a key as its
`key_part`: the first 20 hex digits of its SHA-256, each written as a letter from a to p. The same
name always gives the same part, so the same condition always has the same key, and alert-hub
counts an alert sent again as a repeat (rule 21). What has to reach the Warden each time it's
raised, held work and an exposure's telling, has a key for each time instead, ended in alert-hub's
raised-again segment. The alert's title names the work; the key doesn't have to.

Each alert ends in one of two ways. The book of alerts resolves one when a whole look no longer
finds its condition (`sds.instance.alert_book`): so it is with every key here but those that say
otherwise. The others stay open until a person closes them in alert-hub.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Final

from sds.instance.alarm import Condition
from sds.intake.answers import Taken
from sds.modules.alert_hub.alert import raised_again
from sds.record.member_entries import MemberName

_AS_LETTERS: Final = str.maketrans("0123456789abcdef", "abcdefghijklmnop")
_PART_LENGTH: Final = 20
_CRITICAL: Final = frozenset({Condition.STOPPED, Condition.STUCK, Condition.REFUSED})


def key_part(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:_PART_LENGTH].translate(_AS_LETTERS)


@dataclass(frozen=True)
class WorkAlerts:
    """Meets `sds.instance.alarm.AlertSetup` for the instance named `instance`. An expired version's
    alert and a launch left's stay open until a person closes them: each happened once."""

    instance: str

    def key(self, work: str, condition: Condition, count: int | None) -> str:
        key = f"sds:{key_part(self.instance)}:work:{key_part(work)}:{condition.name.lower()}"
        if condition is Condition.LAUNCH_LEFT:
            return f"{key}:round{count}"
        return raised_again(key, count)

    def severity(self, work: str, condition: Condition) -> str:
        return "critical" if condition in _CRITICAL else "warning"


@dataclass(frozen=True)
class ServerErrorAlerts:
    """Meets `sds.instance.web.server_errors.ServerErrorSetup` for the instance named `instance`:
    one key for each route and exception type, so a cause that repeats is one open alert. A server
    error is critical: a path that answers 500 can leave a client's approval unanswered. It happened
    once, so its alert stays open until a person closes it."""

    instance: str

    def key(self, route: str, error_type: str) -> str:
        return f"sds:{key_part(self.instance)}:server-error:{key_part(f'{route} {error_type}')}"

    def severity(self, route: str, error_type: str) -> str:
        return "critical"


def pass_key(instance: str) -> str:
    return f"sds:{key_part(instance)}:pass-raised"


def lock_key(instance: str) -> str:
    """The runner's lock not taken: it stays open until a person closes it."""
    return f"sds:{key_part(instance)}:lock-not-taken"


def reporter_key(instance: str, lane: str) -> str:
    return f"sds:{key_part(instance)}:reporter-raised:{key_part(lane)}"


def stop_key(instance: str) -> str:
    return f"sds:{key_part(instance)}:stop-unreadable"


def path_key(instance: str) -> str:
    """The key the path to alert-hub is checked on. No alert ever fires on it."""
    return f"sds:{key_part(instance)}:path-check"


def alarm_key(instance: str, work: str) -> str:
    return f"sds:{key_part(instance)}:alarm-unchecked:{key_part(work)}"


def not_stored_key(key: str, taken: Taken) -> str:
    """`key`, for a report that couldn't check or was refused: each its own alert, so neither hides
    the other, or what the lane raises under `key` itself."""
    return f"{key}:{'refused' if taken is Taken.REFUSED else 'unchecked'}"


def read_key(instance: str, work: str) -> str:
    return f"sds:{key_part(instance)}:read-failed:{key_part(work)}"


def step_key(instance: str, work: str) -> str:
    return f"sds:{key_part(instance)}:step-raised:{key_part(work)}"


def restart_key(instance: str, member: MemberName | None) -> str:
    """One key for each member whose app's restarts are past their limit, and one for the client's
    members."""
    about = json.dumps(None if member is None else [member.client, member.name])
    return f"sds:{key_part(instance)}:restart:{key_part(about)}"


def down_key(instance: str, member: MemberName) -> str:
    """One key for each member's app that's down, resolved once the app is back, also after a
    restart."""
    about = json.dumps([member.client, member.name])
    return f"sds:{key_part(instance)}:app-down:{key_part(about)}"


def backup_key(instance: str, member: MemberName | None) -> str:
    """One key for each member whose backups missed a night, and one for the client's members."""
    about = json.dumps(None if member is None else [member.client, member.name])
    return f"sds:{key_part(instance)}:backup:{key_part(about)}"


def record_backup_key(instance: str) -> str:
    """The one key for the instance's own record missing a night's backup."""
    return f"sds:{key_part(instance)}:record-backup"


def rotation_key(instance: str, secret: str | None) -> str:
    """One key for each secret house rule 2's lane reports, and one for the works it can't read."""
    return f"sds:{key_part(instance)}:rotation:{key_part(secret or '')}"


def credential_key(instance: str, state: str) -> str:
    """One key for each way Change Manager's credential isn't known to work."""
    return f"sds:{key_part(instance)}:credential:{key_part(state)}"


def exposure_key(instance: str, work: str) -> str:
    """One key for each exposure's notice: its first telling's, and what the key of any other alert
    about the notice starts with. A telling's alert stays open until a person closes it."""
    return f"sds:{key_part(instance)}:exposure:{key_part(work)}"


def telling_key(instance: str, work: str, number: int) -> str:
    """One key for each telling of an exposure, by its `number` in the record, from 1: alert-hub
    tells no one of a repeat on a key whose alert is open. Each stays open until a person closes
    it."""
    return raised_again(exposure_key(instance, work), number - 1)


def exposed_rotation_key(instance: str, work: str) -> str:
    """One key for each rotation of an exposed secret, resolved once the rotation ends with the new
    value in use, also after a restart. One that ends any other way leaves it open until a person
    closes it, since the exposed value may still work."""
    return f"sds:{key_part(instance)}:exposed-rotation:{key_part(work)}"


def client_age_key(instance: str, secret: str) -> str:
    """One key for each secret past its age, whoever rotates it."""
    return f"sds:{key_part(instance)}:client-age:{key_part(secret)}"


def report_key(instance: str, member: MemberName | None, dependency: str | None) -> str:
    """One key for each member and dependency the npm lane reports on."""
    about = json.dumps(None if member is None else [member.client, member.name, dependency])
    return f"sds:{key_part(instance)}:report:{key_part(about)}"


def vulnerability_key(instance: str, member: MemberName, dependency: str, version: str) -> str:
    """One key for each member, and each dependency and version it installs with a known
    vulnerability SDS doesn't fix."""
    about = json.dumps([member.client, member.name, dependency, version])
    return f"sds:{key_part(instance)}:vulnerable:{key_part(about)}"
