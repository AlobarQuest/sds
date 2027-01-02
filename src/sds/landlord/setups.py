"""How the hosting is set to run an app or a database, as a takeover's move (`move_checks`)
and a deploy of an image the landlord built (`app_images`) read it before they change anything, and
where a deployment of an app stands. `coolify_setups` reads
them from Coolify's replies. None holds a setting's value or an address."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Limits:
    """How much CPU and memory a container may take, each rounded up to a whole number; 0 for no
    limit."""

    cpu_millicores: int
    memory_mib: int

    @property
    def are_set(self) -> bool:
        return self.cpu_millicores > 0 and self.memory_mib > 0


@dataclass(frozen=True)
class HealthCheck:
    """The hosting's health check of an app: the path it asks for and the status it expects, or no
    path for one that runs a command."""

    path: str | None
    status: int


@dataclass(frozen=True)
class AppSetup:
    """`pin` is the commit the hosting is set to deploy, or a name for the branch's head; `health`
    is None when the check is off."""

    pin: str
    limits: Limits
    health: HealthCheck | None
    has_previews: bool
    has_a_fixed_name: bool
    has_a_fixed_address: bool
    has_host_entries: bool
    publishes_a_port: bool
    has_more_names: bool
    deploys_on_a_push: bool


@dataclass(frozen=True)
class DatabaseSetup:
    limits: Limits
    is_public: bool
    publishes_a_port: bool


@dataclass(frozen=True)
class Deployments:
    """An app's latest deployments: whether one is waiting or running, and how the last one stands,
    in the hosting's word, or None when it has had none."""

    under_way: bool
    last: str | None
