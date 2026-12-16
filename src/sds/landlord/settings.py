"""The landlord's settings, read once at start from its environment. Each names a value or where
one is; none holds a secret. The GitHub App's key and Coolify's token are files placed for the
process's user alone (D-168's shape), read at each ask.

- `SDS_LANDLORD_PORT`: the port it listens on, behind the shared proxy; `DEFAULT_PORT` when unset.
- `SDS_LANDLORD_COMMIT`: the commit it was built from, 40 lowercase hex, a build argument.
- `SDS_LANDLORD_CLIENTS`: its list of each client's resources (`clients`).
- `SDS_LANDLORD_CREDENTIAL_HASHES`: each client's credential hash (`credentials`).
- `SDS_LANDLORD_GITHUB_APP_ID`: the GitHub App's id.
- `SDS_LANDLORD_GITHUB_APP_KEY_FILE`: where the App's private key is placed.
- `SDS_LANDLORD_COOLIFY_HOST`: Coolify's host, reached over https.
- `SDS_LANDLORD_COOLIFY_TOKEN_FILE`: where Coolify's API token is placed.

A path is absolute. A setting missing or of the wrong shape raises `SettingError`, which names
each one and never its value.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from sds.checks.word_list import COMMIT
from sds.identity_and_secrets.outbound import HOST

DEFAULT_PORT: Final = 8080
APP_ID: Final = re.compile(r"[1-9][0-9]*")
PORT: Final = re.compile(r"[1-9][0-9]{0,4}")
LARGEST_PORT: Final = 65535


class SettingError(Exception):
    def __init__(self, settings: tuple[str, ...]) -> None:
        super().__init__(f"these settings are missing or of the wrong shape: {', '.join(settings)}")
        self.settings = settings


@dataclass(frozen=True)
class Settings:
    port: int
    commit: str
    clients: Path
    hashes: Path
    github_app_id: str
    github_app_key: Path
    coolify_host: str
    coolify_token: Path


def _matching(pattern: re.Pattern[str]) -> Callable[[str], str | None]:
    return lambda given: given if pattern.fullmatch(given) else None


def _absolute(given: str) -> Path | None:
    return Path(given) if given and Path(given).is_absolute() else None


def _port(given: str) -> int | None:
    return int(given) if PORT.fullmatch(given) and int(given) <= LARGEST_PORT else None


READERS: Final[dict[str, tuple[str, Callable[[str], object]]]] = {
    "port": ("SDS_LANDLORD_PORT", _port),
    "commit": ("SDS_LANDLORD_COMMIT", _matching(COMMIT)),
    "clients": ("SDS_LANDLORD_CLIENTS", _absolute),
    "hashes": ("SDS_LANDLORD_CREDENTIAL_HASHES", _absolute),
    "github_app_id": ("SDS_LANDLORD_GITHUB_APP_ID", _matching(APP_ID)),
    "github_app_key": ("SDS_LANDLORD_GITHUB_APP_KEY_FILE", _absolute),
    "coolify_host": ("SDS_LANDLORD_COOLIFY_HOST", _matching(HOST)),
    "coolify_token": ("SDS_LANDLORD_COOLIFY_TOKEN_FILE", _absolute),
}
DEFAULTS: Final = {"SDS_LANDLORD_PORT": str(DEFAULT_PORT)}


def settings_from(environment: Mapping[str, str]) -> Settings:
    read, bad = {}, []
    for field, (name, reader) in READERS.items():
        value = reader(environment.get(name, DEFAULTS.get(name, "")))
        if value is None:
            bad.append(name)
        read[field] = value
    if bad:
        raise SettingError(tuple(bad))
    return Settings(**read)
