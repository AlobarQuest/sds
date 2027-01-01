"""What a move to the landlord's build reads from Coolify's replies (`app_copies`), each checked
before it's used (rule 30).

- The settings that the new application is given are `GIVEN`, each just as the old one has it. An
  empty one is left out. Only five can be empty: `limits_cpuset`, `custom_docker_run_options`, and
  the health check's command, port, and response text. Coolify has no default for those, and takes
  null to clear one. `custom_docker_run_options` may hold host entries alone.
- `PLAIN` and `PLAIN_SETTINGS` are the settings that a new application has only as a new one does.
  One that's set otherwise is what the move would lose. A scheduled task is another.
- An application's variables are all but a preview's, in Coolify's own order. `value` is what was
  given, and `real_value` has the references in it resolved.

Each key and each default is from Coolify 4.7.13's source, `app/Models/Application.php`,
`app/Models/ApplicationSetting.php`, and `database/migrations/`, and hasn't run against a real one
in a proof that `docs/operations/proofs.md` holds. A key that's missing or of another shape is
`VendorFailed`, which names the key and never quotes the reply. Some are given only to a token with
the `read:sensitive` ability.
"""

import re
from collections.abc import Mapping
from typing import Any, Final

from sds.identity_and_secrets.landlord_set import is_a_variable_name
from sds.landlord.app_copies import AppCopy, Variable
from sds.landlord.vendors import VendorFailed

RUN_OPTIONS: Final = "custom_docker_run_options"
PORTS: Final = "ports_exposes"
GIVEN: Final = (
    PORTS,
    RUN_OPTIONS,
    "limits_cpus",
    "limits_cpuset",
    "limits_cpu_shares",
    "limits_memory",
    "limits_memory_swap",
    "limits_memory_swappiness",
    "limits_memory_reservation",
    "max_restart_count",
    "health_check_enabled",
    "health_check_type",
    "health_check_command",
    "health_check_path",
    "health_check_port",
    "health_check_host",
    "health_check_method",
    "health_check_return_code",
    "health_check_scheme",
    "health_check_response_text",
    "health_check_interval",
    "health_check_timeout",
    "health_check_retries",
    "health_check_start_period",
)
NONE: Final = (None, "")
# What each setting is on an application that the landlord makes.
PLAIN: Final[Mapping[str, tuple[object, ...]]] = {
    "build_pack": ("dockerfile",),
    "dockerfile_target_build": NONE,
    "pre_deployment_command": NONE,
    "post_deployment_command": NONE,
    "ports_mappings": NONE,
    "custom_network_aliases": NONE,
    "redirect": ("both",),
    "noindex_domains": (*NONE, []),
    "is_http_basic_auth_enabled": (False,),
}
PLAIN_SETTINGS: Final[Mapping[str, tuple[object, ...]]] = {
    # Coolify writes the proxy's labels only while this is on, so off means labels of its own.
    "is_container_label_readonly_enabled": (True,),
    "is_container_label_escape_enabled": (True,),
    "is_force_https_enabled": (True,),
    "is_gzip_enabled": (True,),
    "is_stripprefix_enabled": (True,),
    "is_permanent_redirect_enabled": (False,),
    "traefik_certificate_resolver": NONE,
    "is_static": (False,),
    "is_spa": (False,),
    "is_preview_deployments_enabled": (False,),
    "is_consistent_container_name_enabled": (False,),
    "custom_container_name_prefix": NONE,
    "custom_internal_name": NONE,
    "connect_to_docker_network": (False,),
    "is_gpu_enabled": (False,),
    "is_log_drain_enabled": (False,),
    "stop_grace_period": (None,),
    "rolling_update_drain_seconds": (None, 5),
    "include_source_commit_in_build": (False,),
}
TASKS: Final = "scheduled tasks"
FLAGS: Final = ("is_literal", "is_multiline", "is_shown_once", "is_runtime", "is_buildtime")
COMMENT: Final = "comment"
A_PORT: Final = r"[0-9]{1,5}"
SOME_PORTS: Final = re.compile(rf"({A_PORT})(?:,{A_PORT})*")
AN_ENTRY: Final = r"--add-host[ =][A-Za-z0-9.-]+:[0-9a-fA-F.:]+"
HOST_ENTRIES: Final = re.compile(rf"(?:{AN_ENTRY}(?: +{AN_ENTRY})*)?")


def copy_in(application: Mapping[str, Any], tasks: object) -> AppCopy:
    settings = application.get("settings")
    if not isinstance(settings, dict):
        raise _unread("settings")
    if not isinstance(tasks, list):
        raise VendorFailed("Coolify's reply doesn't list the application's scheduled tasks")
    given = {key: _read(application, key) for key in GIVEN}
    options, ports = given[RUN_OPTIONS], given[PORTS]
    if not isinstance(options, str | None):
        raise _unread(RUN_OPTIONS)
    read = SOME_PORTS.fullmatch(ports) if isinstance(ports, str) else None
    if read is None:
        raise _unread(PORTS)
    lost = [
        *_not_plain(application, PLAIN),
        *_not_plain(settings, PLAIN_SETTINGS),
        *([RUN_OPTIONS] if HOST_ENTRIES.fullmatch((options or "").strip()) is None else []),
        *([TASKS] if tasks else []),
    ]
    kept = {key: value for key, value in given.items() if value not in NONE}
    return AppCopy(settings=kept, would_lose=tuple(lost), port=int(read[1]))


def _not_plain(given: Mapping[str, Any], plain: Mapping[str, tuple[object, ...]]) -> list[str]:
    return [key for key, allowed in plain.items() if _read(given, key) not in allowed]


def _read(given: Mapping[str, Any], key: str) -> Any:
    if key not in given:
        raise _unread(key)
    return given[key]


def copied_variables_in(given: object) -> tuple[Variable, ...]:
    if not isinstance(given, list) or not all(isinstance(each, dict) for each in given):
        raise VendorFailed("Coolify's reply doesn't list the application's variables")
    found = [_variable(each) for each in given if each.get("is_preview") is not True]
    if len({each.name for each in found}) != len(found):
        raise VendorFailed("Coolify's list holds a variable that isn't named once")
    return tuple(found)


def _variable(given: Mapping[str, Any]) -> Variable:
    name, value, resolved = given.get("key"), given.get("value"), given.get("real_value")
    if not isinstance(name, str) or not is_a_variable_name(name):
        raise VendorFailed("Coolify's list holds a variable whose name can't be read")
    if not isinstance(value, str | None) or not isinstance(resolved, str | None):
        raise VendorFailed("Coolify's list holds a variable whose value can't be read")
    if any(type(given.get(key)) is not bool for key in FLAGS):
        raise VendorFailed("Coolify's list holds a variable whose flags can't be read")
    comment = given.get(COMMENT)
    if not isinstance(comment, str | None):
        raise VendorFailed("Coolify's list holds a variable whose comment can't be read")
    flags = {key: given[key] for key in FLAGS} | {COMMENT: comment}
    # Coolify leaves a locked one's value out, and each one's for a token that may not read them. It
    # gives an empty one as null.
    is_hidden = given["is_shown_once"] or "value" not in given or "real_value" not in given
    return Variable(name, value or "", resolved or "", flags, is_hidden)


def as_sent(variable: Variable) -> dict[str, object]:
    """The variable as Coolify's bulk call takes it."""
    return {"key": variable.name, "value": variable.value, "is_preview": False, **variable.flags}


def conflicts_in(given: Mapping[str, Any]) -> frozenset[str]:
    """The uuid of each resource that holds a domain which was asked for, from Coolify's refusal."""
    listed = given.get("conflicts")
    if not isinstance(listed, list) or not listed:
        raise VendorFailed("Coolify refuses the domains, and doesn't say what holds them")
    held = [each.get("resource_uuid") if isinstance(each, dict) else None for each in listed]
    if not all(isinstance(each, str) for each in held):
        raise VendorFailed("Coolify refuses the domains, and doesn't say what holds them")
    return frozenset(str(each) for each in held)


def _unread(key: str) -> VendorFailed:
    return VendorFailed(f"Coolify's reply doesn't give {key} as it should")
