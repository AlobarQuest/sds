"""What a takeover's move reads from Coolify's replies (`setups`), each checked before it's used
(rule 30).

- An application's: its pin is `git_commit_sha`; its limits `limits_cpus`, a number of cores, and
  `limits_memory`, as Docker takes it, each `0` for none; its health check `health_check_enabled`,
  `health_check_type`, `http` or `cmd`, `health_check_path`, and `health_check_return_code`; the
  ports it publishes `ports_mappings`; its other names on its network `custom_network_aliases`; and
  its other options `custom_docker_run_options`, where only `--ip` and
  `--add-host` matter here. In its `settings`,
  `is_preview_deployments_enabled`, `is_auto_deploy_enabled`, and what fixes its container's name:
  `is_consistent_container_name_enabled` and `custom_container_name_prefix`.
- A database's: `limits_cpus`, `limits_memory`, `is_public`, and `ports_mappings`.
- An application's deployments: `GET /api/v1/deployments/applications/{uuid}` gives `deployments`,
  the newest first, each with its `status`. Each can hold its log, which is never taken.

Coolify 4.7.13's source gives these shapes, and a takeover's move and put-back have read them from a
real one (`docs/operations/proofs.md`). A key that's missing or of another shape is
`VendorFailed`, which names the key and never quotes the reply.
"""

import re
from collections.abc import Mapping
from decimal import ROUND_CEILING, Decimal
from typing import Any, Final

from sds.landlord.setups import AppSetup, DatabaseSetup, Deployments, HealthCheck, Limits
from sds.landlord.vendors import VendorFailed

# What Coolify takes as an application's commit: a full one, or a name such as `HEAD`.
PIN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,254}")
CPUS: Final = re.compile(r"[0-9]{1,6}(?:\.[0-9]{1,9})?|\.[0-9]{1,9}")
MEMORY: Final = re.compile(r"([0-9]{1,15}(?:\.[0-9]{1,9})?)([bkmg]?)b?", re.IGNORECASE)
MIB: Final = 1024**2
BYTES: Final = {"": 1, "b": 1, "k": 1024, "m": MIB, "g": 1024**3}
FIXED_ADDRESS: Final = re.compile(r"(?:^|\s)--ip6?(?:[\s=]|$)")
HOST_ENTRY: Final = re.compile(r"(?:^|\s)--add-host(?:[\s=]|$)")
UNDER_WAY: Final = frozenset({"queued", "in_progress"})
ENDED: Final = frozenset({"finished", "failed", "cancelled-by-user", "skipped"})


def app_setup_in(given: Mapping[str, Any]) -> AppSetup:
    settings = given.get("settings")
    if not isinstance(settings, dict):
        raise _unread("settings")
    fixed = _flag(settings, "is_consistent_container_name_enabled")
    options = _text(given, "custom_docker_run_options")
    return AppSetup(
        pin=_pin(given),
        limits=_limits(given),
        health=_health(given),
        has_previews=_flag(settings, "is_preview_deployments_enabled"),
        has_a_fixed_name=fixed or bool(_text(settings, "custom_container_name_prefix")),
        has_a_fixed_address=FIXED_ADDRESS.search(options) is not None,
        has_host_entries=HOST_ENTRY.search(options) is not None,
        publishes_a_port=bool(_text(given, "ports_mappings")),
        has_more_names=bool(_text(given, "custom_network_aliases")),
        deploys_on_a_push=_flag(settings, "is_auto_deploy_enabled"),
    )


def database_setup_in(given: Mapping[str, Any]) -> DatabaseSetup:
    return DatabaseSetup(
        limits=_limits(given),
        is_public=_flag(given, "is_public"),
        publishes_a_port=bool(_text(given, "ports_mappings")),
    )


def deployments_in(given: Mapping[str, Any]) -> Deployments:
    listed = given.get("deployments")
    if not isinstance(listed, list) or not all(isinstance(each, dict) for each in listed):
        raise _unread("deployments")
    statuses = [each.get("status") for each in listed]
    if any(not isinstance(each, str) or each not in UNDER_WAY | ENDED for each in statuses):
        raise _unread("status")
    return Deployments(bool(UNDER_WAY & set(statuses)), statuses[0] if statuses else None)


def is_a_pin(given: object) -> bool:
    return isinstance(given, str) and PIN.fullmatch(given) is not None


def _pin(given: Mapping[str, Any]) -> str:
    pin = given.get("git_commit_sha")
    if not isinstance(pin, str) or not is_a_pin(pin):
        raise _unread("git_commit_sha")
    return pin


def _limits(given: Mapping[str, Any]) -> Limits:
    cpus, memory = given.get("limits_cpus"), given.get("limits_memory")
    if not isinstance(cpus, str) or CPUS.fullmatch(cpus) is None:
        raise _unread("limits_cpus")
    read = MEMORY.fullmatch(memory) if isinstance(memory, str) else None
    if read is None:
        raise _unread("limits_memory")
    size = Decimal(read[1]) * BYTES[read[2].lower()]
    return Limits(_whole(Decimal(cpus) * 1000), _whole(size / MIB))


def _whole(given: Decimal) -> int:
    return int(given.to_integral_value(ROUND_CEILING))


def _health(given: Mapping[str, Any]) -> HealthCheck | None:
    if not _flag(given, "health_check_enabled"):
        return None
    kind, path = given.get("health_check_type"), given.get("health_check_path")
    status = given.get("health_check_return_code")
    if type(status) is not int:
        raise _unread("health_check_return_code")
    if kind == "cmd":
        return HealthCheck(None, status)
    if kind != "http":
        raise _unread("health_check_type")
    if not isinstance(path, str) or not path.startswith("/"):
        raise _unread("health_check_path")
    return HealthCheck(path, status)


def _flag(given: Mapping[str, Any], key: str) -> bool:
    if type(given.get(key)) is not bool:
        raise _unread(key)
    return given[key]


def _text(given: Mapping[str, Any], key: str) -> str:
    """The text at `key`, which Coolify gives as null for none."""
    if key not in given or not isinstance(given[key], str | None):
        raise _unread(key)
    return (given[key] or "").strip()


def _unread(key: str) -> VendorFailed:
    return VendorFailed(f"Coolify's reply doesn't give {key} as it should")
