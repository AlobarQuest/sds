"""Asks an app at its own public addresses, as anybody reaches it, through the outbound guard: what
a takeover's move checks before it changes anything, and once the app has moved or is put back.

It asks for the path of the hosting's health check, with no credential, and reads no body. Each
address has to answer with the status the health check expects, or redirect over HTTPS to the same
path at another of them that does. An app whose health check runs a command says no path, so `/` is
asked, and any status that isn't an error will do, a redirect to another of its own pages among
them."""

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
HTTPS_PORT: Final = 443


@dataclass(frozen=True)
class OwnAddress:
    hosts: tuple[str, ...]
    path: str
    # The status it has to answer with, or None for any that isn't an error.
    status: int | None

    def ask(self, outbound: Outbound) -> None:
        """`VendorFailed` unless the app answers as it should: at each host itself, or at another of
        them that it redirects to."""
        redirects = {host: self._redirect_of(outbound, host) for host in self.hosts}
        for host in self.hosts:
            passed = {host}
            while (to := redirects.get(host, "")) is not None:
                if to in passed or to not in redirects:
                    raise VendorFailed("an address of the app's redirects to none that answers")
                passed.add(to)
                host = to

    def _redirect_of(self, outbound: Outbound, host: str) -> str | None:
        """The host that `host` redirects to, empty for none that can be told, or None when the app
        answers there itself."""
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
        except Redirected as redirect:
            # Not swallowed: where it leads is what's given back.
            to = _redirected_to(redirect, host, self.path)
            return None if to == host and self.status is None else to
        except (Refused, NoAnswer, ValueError) as error:
            raise VendorFailed(f"{host} gave no answer: {type(error).__name__}") from None
        if status >= AN_ERROR if self.status is None else status != self.status:
            raise VendorFailed(f"{host} answered {status}")
        return None


def _redirected_to(redirect: Redirected, host: str, path: str) -> str:
    """The host it leads to, or empty when that isn't `host` or the same `path` at another, which is
    all that's asked there."""
    try:
        to = urlsplit("" if redirect.location is None else redirect.location.reveal())
        named, port = to.hostname, to.port
    except ValueError:
        # Not swallowed: an address that can't be read is no host, and the caller fails on it.
        return ""
    if to.scheme == "" and to.netloc == "" and to.path:
        return host
    is_asked = (to.path or "/", to.query) == (path, "") and port in (None, HTTPS_PORT)
    return named if named and to.scheme == "https" and (named == host or is_asked) else ""


def hosts_of(domains: Sequence[str]) -> tuple[str, ...]:
    return tuple(sorted({urlsplit(each).hostname or "" for each in domains}))


def own_address(domains: Sequence[str], health: HealthCheck) -> OwnAddress:
    """Where the app is asked, or `VendorFailed` when it has no address to ask it at."""
    if not domains or not all(WHOLE.fullmatch(each) for each in domains):
        raise VendorFailed("the app needs addresses over HTTPS, with no path, to be asked at")
    status = None if health.path is None else health.status
    return OwnAddress(hosts_of(domains), health.path or "/", status)
