"""Which rotation takes a secret: each secret SDS rotates (`ROTATED`) has its own, and a step for
any other is refused before anything is asked (rule 25). The secret store station asks its steps
here."""

from collections.abc import Mapping
from typing import Protocol

from sds.identity_and_secrets.inventory import ROTATED
from sds.identity_and_secrets.rotation_call import StepAnswer
from sds.identity_and_secrets.rotation_values import check_rotated
from sds.identity_and_secrets.values import Fingerprint


class RotatesASecret(Protocol):
    """A rotation's steps (`rotation`)."""

    def make(self, work: str, secret: str) -> StepAnswer: ...

    def check(self, work: str, secret: str, temporary: str) -> StepAnswer: ...

    def keep(self, work: str, secret: str, temporary: str, made: Fingerprint) -> StepAnswer: ...

    def switch(
        self,
        work: str,
        secret: str,
        temporary: str,
        made: Fingerprint,
        kept: str,
        old: Fingerprint,
    ) -> StepAnswer: ...

    def confirm(self, secret: str) -> StepAnswer: ...

    def delete(self, work: str, secret: str, temporary: str) -> StepAnswer: ...

    def delete_kept(self, work: str, secret: str, kept: str) -> StepAnswer: ...


class Rotations:
    def __init__(self, each: Mapping[str, RotatesASecret]) -> None:
        if set(each) != set(ROTATED):
            raise ValueError("each secret SDS rotates has its rotation, and no other has one")
        self._each = dict(each)

    def of(self, secret: str) -> RotatesASecret:
        check_rotated(secret)
        return self._each[secret]
