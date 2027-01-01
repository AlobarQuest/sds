"""What a takeover's list reads from Coolify's replies (`take_over_list`), each checked before it's
used (rule 30): an application's domains, its storage, the places it runs, and its variables.

- Its domains are its `fqdn`, addresses with a comma between them, or null for none. A Compose
  application gives a domain for each of its services elsewhere, which isn't read.
- Its storage is `persistent_storages`, volumes and mounted folders, and `file_storages`, files and
  folders on the server. A file's `content` can hold a secret, so it's never taken.
- Each of its places is a `network` of one server, by the `server_uuid`.
- Its variables are each one's name, and its value where Coolify gives one: it hides a locked one's.
  A preview's are left out. It can give a literal one's value in quotes of its own, which are taken
  off.

Coolify 4.7.13's source gives these shapes, and a takeover has read them from a real one
(`docs/operations/proofs.md`), though not from a Compose application. A reply of another
shape is `VendorFailed`, whose reason never quotes it.
"""

import re
from collections.abc import Mapping
from typing import Any, Final

from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.identity_and_secrets.landlord_set import is_a_variable_name
from sds.identity_and_secrets.outbound import HOST
from sds.landlord.vendors import AppPlace, AppSettings, AppStorage, AppVariables, VendorFailed

# A domain as Coolify holds one: never with a name or a password in it, a query, or a fragment.
DOMAIN: Final = re.compile(rf"https?://{HOST.pattern}(?::[0-9]{{1,5}})?(?:/[A-Za-z0-9._~/-]*)?")
NETWORK: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
A_NAME: Final = re.compile(r"[ -~]{1,255}")
A_PATH: Final = re.compile(r"[/.~][^\x00-\x1f\x7f\ud800-\udfff]{0,4095}")
COMPOSE: Final = "dockercompose"


def domains_in(application: Mapping[str, Any]) -> tuple[str, ...]:
    if application.get("build_pack") == COMPOSE:
        raise VendorFailed("a Compose application's domains aren't read")
    if "fqdn" not in application:
        raise VendorFailed("Coolify's reply doesn't give the application's domains")
    given = application["fqdn"]
    if given is None or given == "":
        return ()
    domains = [each.strip() for each in given.split(",")] if isinstance(given, str) else [""]
    if not all(DOMAIN.fullmatch(each) for each in domains):
        raise VendorFailed("Coolify's reply gives a domain that can't be read")
    return tuple(sorted(domains))


def name_in(application: Mapping[str, Any]) -> str:
    name = application.get("name")
    if not isinstance(name, str) or A_NAME.fullmatch(name) is None:
        raise VendorFailed("Coolify's reply doesn't give the application's name")
    return name


def storage_in(given: Mapping[str, Any]) -> tuple[AppStorage, ...]:
    volumes = _objects(given.get("persistent_storages"), "the application's storage")
    files = _objects(given.get("file_storages"), "the application's storage")
    found = [_volume(each) for each in volumes] + [_file(each) for each in files]
    return tuple(sorted(found, key=lambda each: (each.mount_path, each.kind, each.name)))


def _volume(given: Mapping[str, Any]) -> AppStorage:
    name, host_path = given.get("name"), given.get("host_path")
    if not isinstance(name, str) or A_NAME.fullmatch(name) is None:
        raise VendorFailed("Coolify's reply gives a volume with no name")
    mounted = _path(given.get("mount_path"))
    return AppStorage("volume", name, mounted, None if not host_path else _path(host_path))


def _file(given: Mapping[str, Any]) -> AppStorage:
    is_a_folder = given.get("is_directory")
    if type(is_a_folder) is not bool:
        raise VendorFailed("Coolify's reply doesn't say whether a storage is a folder")
    kind = "folder" if is_a_folder else "file"
    return AppStorage(kind, "", _path(given.get("mount_path")), _path(given.get("fs_path")))


def _path(given: object) -> str:
    if not isinstance(given, str) or A_PATH.fullmatch(given) is None:
        raise VendorFailed("Coolify's reply gives a storage's path that can't be read")
    return given


def places_in(given: object) -> tuple[AppPlace, ...]:
    places = []
    for each in _objects(given, "where the application runs"):
        network, server = each.get("network"), each.get("server_uuid")
        if not isinstance(network, str) or NETWORK.fullmatch(network) is None:
            raise VendorFailed("Coolify's reply doesn't give the application's network")
        if not isinstance(server, str) or not is_a_name(server):
            raise VendorFailed("Coolify's reply doesn't give the application's server")
        places.append(AppPlace(network, server))
    if not places:
        raise VendorFailed("Coolify's reply gives nowhere the application runs")
    return tuple(places)


def variables_in(given: object) -> AppVariables:
    values, hidden = {}, set()
    for each in _objects(given, "the application's variables"):
        if each.get("is_preview") is True:
            continue
        key, value = each.get("key"), _value(each)
        if not isinstance(key, str) or not is_a_variable_name(key):
            raise VendorFailed("Coolify's list holds a variable whose name can't be read")
        if key in values or key in hidden:
            raise VendorFailed("Coolify's list holds a variable that isn't named once")
        if isinstance(value, str):
            values[key] = value
        else:
            hidden.add(key)
    return AppVariables(AppSettings(values), frozenset(hidden))


def _value(given: Mapping[str, Any]) -> object:
    """The variable's value as the application gets it, or None for a hidden one."""
    resolved = given.get("real_value")
    if not isinstance(resolved, str):
        return given.get("value")
    literal = given.get("is_literal") is True or given.get("is_multiline") is True
    quoted = len(resolved) > 1 and resolved[0] == resolved[-1] == "'"
    return resolved[1:-1] if literal and quoted else resolved


def _objects(given: object, what: str) -> list[Mapping[str, Any]]:
    if not isinstance(given, list) or not all(isinstance(each, dict) for each in given):
        raise VendorFailed(f"Coolify's reply doesn't list {what}")
    return given
