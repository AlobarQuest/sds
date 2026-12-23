"""The keys and severities of the alerts the instance sends: the one place they're made (build
quality 1).

alert-hub takes a key of 1 to 200 of `[A-Za-z0-9._:/-]`, and refuses one that looks like a time or
a counter, such as a run of four digits (`sds.modules.alert_hub.alert`). The instance's name, a
work's, a member's, and a dependency's can hold other characters, so each goes into a key as its
`key_part`: the first 20 hex digits of its SHA-256, each written as a letter from a to p. The same
name always gives the same part, so the same condition always has the same key, and alert-hub
counts an alert sent again as a repeat (rule 21). The alert's title names the work; the key doesn't
have to.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Final

from sds.instance.alarm import Condition
from sds.modules.alert_hub.alert import raised_again
from sds.record.member_entries import MemberName

_AS_LETTERS: Final = str.maketrans("0123456789abcdef", "abcdefghijklmnop")
_PART_LENGTH: Final = 20
_CRITICAL: Final = frozenset({Condition.STOPPED, Condition.STUCK, Condition.REFUSED})


def key_part(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:_PART_LENGTH].translate(_AS_LETTERS)


@dataclass(frozen=True)
class WorkAlerts:
    """Meets `sds.instance.alarm.AlertSetup` for the instance named `instance`."""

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
    error is critical: a path that answers 500 can leave a client's approval unanswered."""

    instance: str

    def key(self, route: str, error_type: str) -> str:
        return f"sds:{key_part(self.instance)}:server-error:{key_part(f'{route} {error_type}')}"

    def severity(self, route: str, error_type: str) -> str:
        return "critical"


def pass_key(instance: str) -> str:
    return f"sds:{key_part(instance)}:pass-raised"


def lock_key(instance: str) -> str:
    return f"sds:{key_part(instance)}:lock-not-taken"


def reporter_key(instance: str) -> str:
    return f"sds:{key_part(instance)}:reporter-raised"


def read_key(instance: str, work: str) -> str:
    return f"sds:{key_part(instance)}:read-failed:{key_part(work)}"


def step_key(instance: str, work: str) -> str:
    return f"sds:{key_part(instance)}:step-raised:{key_part(work)}"


def restart_key(instance: str, member: MemberName | None) -> str:
    """One key for each member whose app's restart report couldn't check, was refused, or is past
    its restarts' limit, and one for the client's members."""
    about = json.dumps(None if member is None else [member.client, member.name])
    return f"sds:{key_part(instance)}:restart:{key_part(about)}"


def backup_key(instance: str, member: MemberName | None, missed: bool) -> str:
    """One key for each member whose backup report couldn't check or was refused, one for each
    member whose backups missed a night, and one for the client's members."""
    about = json.dumps(None if member is None else [member.client, member.name])
    what = "backup-missed" if missed else "backup"
    return f"sds:{key_part(instance)}:{what}:{key_part(about)}"


def rotation_key(instance: str, secret: str) -> str:
    """One key for each secret whose house rule 2 report couldn't check or was refused."""
    return f"sds:{key_part(instance)}:rotation:{key_part(secret)}"


def exposure_key(instance: str, work: str) -> str:
    """One key for each exposure's notice, raised each time it's told, or when it couldn't check."""
    return f"sds:{key_part(instance)}:exposure:{key_part(work)}"


def client_age_key(instance: str, secret: str) -> str:
    """One key for each of the client's own secrets past its age, or whose age couldn't check."""
    return f"sds:{key_part(instance)}:client-age:{key_part(secret)}"


def report_key(instance: str, member: MemberName | None, dependency: str | None) -> str:
    """One key for each member and dependency a report couldn't check, or was refused for."""
    about = json.dumps(None if member is None else [member.client, member.name, dependency])
    return f"sds:{key_part(instance)}:report:{key_part(about)}"
