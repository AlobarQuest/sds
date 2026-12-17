"""The instance's settings' map of secret names to Bitwarden IDs, checked against the inventory:
passed when it gives an ID for each secret the store reads by name and for nothing else; failed,
naming each name missing or not listed; or couldn't check when the map can't be read (rules 20
and 32). The instance's start check calls it. No answer repeats an ID, or a key that isn't a name.
"""

from collections.abc import Mapping

from sds.checks.result import Result
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.identity_and_secrets.inventory import INVENTORY, Reached
from sds.identity_and_secrets.uuids import UUID_HEX
from sds.instance.setting_names import is_a_name

CHECK = "secret IDs"
UNREADABLE = "the settings' map of secret IDs couldn't be read"


def check_secret_ids(ids: object) -> Result:
    return run_check(CHECK, lambda: _found(ids))


def _found(ids: object) -> Found:
    given = _ids_in(ids)
    needed = {secret.name for secret in INVENTORY if secret.reached is Reached.BY_NAME}
    shapes = [
        f"{name}: its Bitwarden ID isn't a UUID"
        for name in sorted(needed & given.keys())
        if UUID_HEX.fullmatch(given[name]) is None
    ]
    missing = [
        f"{name}: the settings give no Bitwarden ID for it"
        for name in sorted(needed - given.keys())
    ]
    unknown = sorted(given.keys() - needed)
    unlisted = [f"{name}: the inventory doesn't list it" for name in unknown if is_a_name(name)]
    if not all(is_a_name(name) for name in unknown):
        unlisted.append("a key that isn't a secret's name")
    things = "secrets the inventory needs a Bitwarden ID for"
    return Found(len(needed), things, tuple(missing + shapes + unlisted))


def _ids_in(ids: object) -> dict[str, str]:
    if not isinstance(ids, Mapping):
        raise CouldntCheckError(f"{UNREADABLE}: it isn't a map")
    try:
        items = list(ids.items())
    except Exception as error:
        # Not swallowed: the answer is couldn't check, naming only the error's type, since its
        # text could hold an ID.
        raise CouldntCheckError(f"{UNREADABLE}: {type(error).__name__}") from error
    if not all(isinstance(name, str) and isinstance(each, str) for name, each in items):
        raise CouldntCheckError(f"{UNREADABLE}: a name or an ID isn't text")
    return dict(items)
