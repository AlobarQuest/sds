"""Which database hosts an app's own settings point to, whatever the engine, for a takeover's list
(`take_over_list`). `app_database` answers a narrower question, before a migration.

A setting points to a database's host when its value holds a database's address, or when its name
says it's a host, such as `PGHOST` or `DB_HOST`. An address is read strictly (`host_in`), so a part
of a password is never taken for a host. A setting that points to one in a way this doesn't read,
such as an address of several hosts or a file's name, and one whose value the hosting hides, is
given by its own name: it couldn't be checked, and is never left out. No value is given, only a host
that was read whole (rule 23).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from sds.landlord.app_database import HOST, UNREAD, address_of, host_in
from sds.landlord.vendors import AppVariables

ENGINES: Final = (
    r"(?:postgres(?:ql)?|postgis|mysql2?|mariadb|mongodb|rediss?|valkeys?|keydb|clickhouse"
    r"|cockroachdb|sqlserver|mssql)"
)
ANY_SCHEME: Final = re.compile(rf"{ENGINES}(?:\+[a-z0-9_-]+)?://", re.IGNORECASE)
ANY_ADDRESS: Final = address_of(ANY_SCHEME)
# A connection given as keys and values, such as `host=x password=y` or `Server=x;Password=y`.
KEYS_AND_VALUES: Final = re.compile(
    r"(?=.*(?:dbname|database|initial catalog|user|username|user id|uid|password|pwd|port)\s*=)"
    r"(?:.*[;\s])?(?:host|hostaddr|server|data source)\s*=",
    re.IGNORECASE | re.DOTALL,
)
# A setting that's a host by its name, such as `PGHOST`, `DB_READ_HOST`, or `DB_HOST_REPLICA`.
IS_A_HOST: Final = re.compile(
    r"(?:.*_)?(?:PG|POSTGRES|POSTGRESQL|DB|DATABASE|SQL|MYSQL|MARIADB|MONGO|MONGODB|REDIS|VALKEY"
    r"|KEYDB|CLICKHOUSE)_?(?:[A-Z0-9]+_)*(?:HOST|HOSTNAME|SERVER)S?"
    r"(?:_?[0-9]+|_(?:REPLICA|READ|READER|READONLY|RO|WRITE|WRITER|RW|PRIMARY|SECONDARY)S?)?",
    re.IGNORECASE,
)
A_HOST: Final = re.compile(rf"(?P<host>{HOST})(?::[0-9]+)?", re.IGNORECASE)


@dataclass(frozen=True)
class DatabaseHosts:
    """Each host, with the names of the settings that point to it, and the names of the settings
    whose host couldn't be read."""

    named: Mapping[str, tuple[str, ...]]
    unread: tuple[str, ...]


def database_hosts(variables: AppVariables) -> DatabaseHosts:
    named: dict[str, list[str]] = {}
    unread = set(variables.hidden)
    for name, value in sorted(variables.settings.values.items()):
        if not value.strip() or not _points_to_one(name, value):
            continue
        host = _host(value) if name not in UNREAD else None
        if host is None:
            unread.add(name)
        else:
            named.setdefault(host, []).append(name)
    return DatabaseHosts(
        {host: tuple(names) for host, names in sorted(named.items())}, tuple(sorted(unread))
    )


def _points_to_one(name: str, value: str) -> bool:
    if name in UNREAD or IS_A_HOST.fullmatch(name):
        return True
    return ANY_SCHEME.search(value) is not None or KEYS_AND_VALUES.match(value) is not None


def _host(value: str) -> str | None:
    if ANY_SCHEME.search(value):
        return host_in(value, ANY_ADDRESS)
    read = A_HOST.fullmatch(value)
    return None if read is None else read["host"].lower()
