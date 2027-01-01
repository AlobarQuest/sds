"""The landlord's health as a whole: every check, by its name in the health answer. `/health/ready`
gives it, and the heartbeat sends what it calls for. It asks no vendor: it reads what each schedule
last found, and the list, the free disk, and the note of the last good copy of the landlord's state,
which are the server's own. That copy is a check only once it's set (`state_copy`).

Each client's credential's age (`credential_times`) is beside those checks, not one of them: a
landlord is as ready with an old credential, and the kit, which waits for it to be ready, is what
places a new one. The health answer shows it, and the heartbeat sends what both call for
(`health_of`), so an old one, or one whose time isn't known, is an alert.

So is the hold of the networks each takeover's move names (`hold_moves`): a failed one, or a move's
damaged record, is one client's, and mustn't make the landlord not ready for the others. And so is
whether the proxy is off each client's landlord network (`proxy_off`), for the same reason.

How many apps Coolify still builds (`app_sources`) is a count, not a check, so it changes no status
and raises no alert."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from sds.checks.result import Result, combine
from sds.landlord.app_sources import built_by_coolify
from sds.landlord.asks import Landlord
from sds.landlord.clients import ListError
from sds.landlord.credential_times import credential_ages
from sds.landlord.journal import JournalError
from sds.landlord.launch_network import readiness as firewalls_readiness

STATE_BACKUP: Final = "state_backup"
# What the health answer says of the state's backup when none is set.
NO_BACKUP: Final = "no backup"
COULDNT_COUNT: Final = "couldn't count"


@dataclass(frozen=True)
class Readiness:
    """Each check's result, and the age of the firewall's in seconds, None before its first."""

    checks: Mapping[str, Result]
    age_s: float | None

    @property
    def whole(self) -> Result:
        """Failed outranks couldn't check, with every reason there is."""
        return _whole("the landlord's readiness", *self.checks.values())


def _whole(name: str, *each: Result) -> Result:
    reason = "; ".join(one.reason for one in each if one.reason)
    return Result(name, combine(name, each).answer, reason)


def apps_coolify_builds(landlord: Landlord) -> tuple[int | str, str]:
    """How many apps Coolify still builds, or `COULDNT_COUNT` with why."""
    try:
        return built_by_coolify(landlord.clients.read(), landlord.launches.journal), ""
    except (ListError, JournalError) as error:
        # Not swallowed: the count says it couldn't be made, never 0, and the log line says why.
        return COULDNT_COUNT, f"the apps Coolify builds couldn't be counted: {error}"


def ages_of(landlord: Landlord) -> Result:
    return credential_ages(landlord.hashes, landlord.credential_age, landlord.launches.now())


def health_of(landlord: Landlord) -> Result:
    """What the heartbeat sends: the readiness, each client's credential's age, the hold of the
    moves' networks, and whether the proxy is off the landlord networks."""
    beside = (ages_of(landlord), landlord.moves.look(), landlord.proxy_off.look())
    return _whole("the landlord's health", readiness_of(landlord).whole, *beside)


def readiness_of(landlord: Landlord) -> Readiness:
    firewall, age_s = firewalls_readiness(landlord.launches)
    checks, copies = landlord.checks, landlord.state_copies
    copied = None if copies is None else copies.look()
    return Readiness(
        {
            "firewall": firewall,
            "list": landlord.clients.in_place(),
            "coolify": landlord.coolifys_version.found(),
            "docker_replies": checks.docker.look(),
            "coolify_replies": checks.coolify.look(),
            "reaper": checks.reaper.look(),
            "disk": checks.disk(),
            **({} if copied is None else {STATE_BACKUP: copied}),
        },
        age_s,
    )
