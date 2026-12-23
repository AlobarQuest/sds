"""The landlord's health as a whole: every check, by its name in the health answer. `/health/ready`
gives it, and the heartbeat sends what it calls for. It asks no vendor: it reads what each schedule
last found, and the list and the free disk, which are the server's own."""

from collections.abc import Mapping
from dataclasses import dataclass

from sds.checks.result import Result, combine
from sds.landlord.asks import Landlord
from sds.landlord.launch_network import readiness as firewalls_readiness


@dataclass(frozen=True)
class Readiness:
    """Each check's result, and the age of the firewall's in seconds, None before its first."""

    checks: Mapping[str, Result]
    age_s: float | None

    @property
    def whole(self) -> Result:
        """Failed outranks couldn't check, with every reason there is."""
        name, each = "the landlord's readiness", tuple(self.checks.values())
        reason = "; ".join(one.reason for one in each if one.reason)
        return Result(name, combine(name, each).answer, reason)


def readiness_of(landlord: Landlord) -> Readiness:
    firewall, age_s = firewalls_readiness(landlord.launches)
    checks = landlord.checks
    return Readiness(
        {
            "firewall": firewall,
            "list": landlord.clients.in_place(),
            "coolify": landlord.coolifys_version.found(),
            "docker_replies": checks.docker.look(),
            "coolify_replies": checks.coolify.look(),
            "reaper": checks.reaper.look(),
            "disk": checks.disk(),
        },
        age_s,
    )
