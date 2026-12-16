"""The two small interfaces the asks reach a vendor through: GitHub for a token (`TokenIssuer`,
which `github_app` gives), and Coolify for a deploy and a set (`Hosting`, which `coolify` gives).
Tests give fakes of each.

A vendor that refuses, fails, or answers outside its contract raises `VendorFailed`, which the
server answers as couldn't check, never as a token, started, or set. Its reason names what went
wrong and never holds a secret or the vendor's text.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sds.identity_and_secrets.values import SecretValue
from sds.landlord.clients import Repository


class VendorFailed(Exception):
    """The vendor gave nothing the ask can use. The message is the reason, which holds no
    secret."""


@dataclass(frozen=True)
class IssuedToken:
    token: SecretValue
    expires_at: datetime


class TokenIssuer(Protocol):
    def token_for(self, repository: Repository) -> IssuedToken:
        """A token for `repository` alone, or `VendorFailed`."""
        ...


class Hosting(Protocol):
    def deploy(self, app: str, commit: str) -> None:
        """Starts a deploy of the application `app` at `commit`, or raises `VendorFailed`."""
        ...

    def set_variable(self, app: str, name: str, value: str) -> None:
        """Sets the variable `name` of the application `app` to `value`, or raises
        `VendorFailed`."""
        ...
