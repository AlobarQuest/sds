"""Which database an app's own settings name, compared with the one a migrate ask names, before
anything is built or run (D-172). A migration's command connects to whatever the app's settings say,
so it's asked for a database only when that's the one they name.

- The asked database is the one on the client's list, by its uuid, and the host the hosting reports
  for it is that uuid, which is how a container on the client's apps network reaches it. A report of
  any other host is couldn't check: the list and the hosting don't agree.
- The settings that count are each one whose value holds a PostgreSQL address, whatever its name,
  since nothing declares which one the command reads, and PostgreSQL's own: `PGHOST`, which is a
  host, and those that name one in a way this doesn't read (`UNREAD`). All of them at the asked
  database's host is that database, and all of them at other hosts is another. None, one that can't
  be read whole, or some at each, doesn't say which database the command would change, so it's
  couldn't check, never that it's the asked one.
- An address is read strictly (`host_in`): one host, and no option that would send the connection to
  another.

A value here can hold a password, so none reaches a reason: each is fixed words (rule 23).
"""

import re
from collections.abc import Mapping
from typing import Final
from urllib.parse import parse_qsl

from sds.landlord.vendors import AppSettings, VendorFailed

SCHEME: Final = re.compile(r"postgres(?:ql)?(?:\+[a-z0-9_-]+)?://", re.IGNORECASE)
HOST: Final = r"[a-z0-9][a-z0-9._-]*"


def address_of(scheme: re.Pattern[str]) -> re.Pattern[str]:
    """An address that starts as `scheme` does, whole. A `/`, `?`, `#`, or `@` in its password has
    to be percent-encoded, or where its host starts isn't certain, so one that isn't is an address
    that can't be read."""
    return re.compile(
        rf"{scheme.pattern}(?:[^\s/?#@]*@)?(?P<host>{HOST})(?::[0-9]+)?"
        r"(?:/[^\s/?#@]*)?(?:\?(?P<options>[^\s#@]*))?",
        re.IGNORECASE,
    )


ADDRESS: Final = address_of(SCHEME)
# The options that name a host of their own, which PostgreSQL's clients take over the address's.
NAMES_A_HOST: Final = frozenset({"host", "hostaddr", "service", "servicefile"})
# The settings PostgreSQL's clients read a host from when nothing else gives one, and the ones that
# give one by its address or in a file.
PGHOST: Final = "PGHOST"
UNREAD: Final = frozenset({"PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE"})
NOT_THE_LISTED: Final = "the hosting's address for the database isn't the listed database's"
NO_ADDRESS: Final = "no setting of the app names a database's host"
UNREADABLE: Final = "a setting of the app names a database's host in a way that can't be read"
SEVERAL: Final = "the app's settings name the asked database and another"


def host_in(address: str, shape: re.Pattern[str] = ADDRESS) -> str | None:
    """The one host that `address`, a PostgreSQL one unless `shape` is another's (`address_of`),
    connects to, in lowercase, or None when it can't be read or doesn't say just one."""
    read = shape.fullmatch(address)
    if read is None:
        return None
    options = {name.lower() for name, _ in parse_qsl(read["options"] or "", keep_blank_values=True)}
    return None if options & NAMES_A_HOST else read["host"].lower()


def is_the_apps(settings: AppSettings, listed: str, reported: str) -> bool:
    """Whether `settings` name the database whose uuid is `listed`, at the host the hosting
    reported for it; False when they name another, and `VendorFailed` when that can't be told."""
    if reported != listed:
        raise VendorFailed(NOT_THE_LISTED)
    at_it = [host == listed for host in _hosts(settings.values)]
    if any(at_it) and not all(at_it):
        raise VendorFailed(SEVERAL)
    return all(at_it)


def _hosts(values: Mapping[str, str]) -> list[str]:
    """The host each setting among `values` that names one names, at least one."""
    hosts = [host_in(value) for value in values.values() if SCHEME.search(value)]
    if PGHOST in values:
        host = values[PGHOST]
        hosts.append(host.lower() if re.fullmatch(HOST, host, re.IGNORECASE) else None)
    hosts += [None for name in values if name in UNREAD]
    read = [host for host in hosts if host is not None]
    if not hosts:
        raise VendorFailed(NO_ADDRESS)
    if len(read) != len(hosts):
        raise VendorFailed(UNREADABLE)
    return read
