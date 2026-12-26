"""Asks an app at its own public addresses, as anybody reaches it, through the outbound guard: what
a takeover's move checks before it changes anything, and once the app has moved or is put back.

It asks for the path of the hosting's health check, with no credential, and reads no body. Each
address has to answer, one of them with the status the health check expects; the others may redirect
there. An app whose health check runs a command says no path, so `/` is asked, and any status that
isn't an error will do."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final
from urllib.parse import urlsplit

from sds.identity_and_secrets.outbound import (
    NoAnswer,
    Outbound,
    Redirected,
    Refused,
    get_permit_for,
)
from sds.landlord.setups import HealthCheck
from sds.landlord.vendors import VendorFailed

SECONDS: Final = 15.0
HEADERS: Final = {"User-Agent": "sds-landlord/1"}
# An app's domain that can be asked: over HTTPS, and with no path. A port here is the container's.
WHOLE: Final = re.compile(r"https://[^/]+/?")
AN_ERROR: Final = 400


@dataclass(frozen=True)
class OwnAddress:
    hosts: tuple[str, ...]
    path: str
    # The status it has to answer with, or None for any that isn't an error.
    status: int | None

    def ask(self, outbound: Outbound) -> None:
        """`VendorFailed` unless the app answers as it should."""
        if not [host for host in self.hosts if self._answers(outbound, host)]:
            raise VendorFailed("each of the app's addresses redirects, and none answers itself")

    def _answers(self, outbound: Outbound, host: str) -> bool:
        """Whether the app answers at `host` itself; False when it redirects."""
        try:
            status = outbound.send(
                "GET",
                host,
                self.path,
                query=(),
                headers=HEADERS,
                permit=get_permit_for(host, self.path),
                credential=None,
                body=None,
                timeout=SECONDS,
                largest_body=0,
            ).status
        except Redirected:
            # Not swallowed: False says it, and the caller needs another address that answers.
            return False
        except (Refused, NoAnswer, ValueError) as error:
            raise VendorFailed(f"{host} gave no answer: {type(error).__name__}") from None
        if status >= AN_ERROR if self.status is None else status != self.status:
            raise VendorFailed(f"{host} answered {status}")
        return True


def hosts_of(domains: Sequence[str]) -> tuple[str, ...]:
    return tuple(sorted({urlsplit(each).hostname or "" for each in domains}))


def own_address(domains: Sequence[str], health: HealthCheck) -> OwnAddress:
    """Where the app is asked, or `VendorFailed` when it has no address to ask it at."""
    if not domains or not all(WHOLE.fullmatch(each) for each in domains):
        raise VendorFailed("the app needs addresses over HTTPS, with no path, to be asked at")
    status = None if health.path is None else health.status
    return OwnAddress(hosts_of(domains), health.path or "/", status)
