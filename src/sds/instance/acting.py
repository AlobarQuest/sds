"""What keeps a process that isn't the record's runner from acting (rules 21, 28).

`Acting` answers whether this process may act: it holds the record's runner lock
(`sds.record.runner_lock`). It's asked before each act, off the runner's loop too, never only at
the start of a pass: before each request the runner's parts send, each call to Bitwarden, each send
to a model, and each entry added. A runner whose lock is lost is refused with `NotTheRunnerError`,
so it starts no further call and adds no entry, and it's told to end. An act already sent can't be
taken back: its reply is an entry, so it's refused too, and the next runner asks again, which each
station answers without acting twice.

The parts here stand in front of what the runner alone uses. The web application has its own, with
none of them, since it answers whether or not this process is the runner.

`RunnersRecord` and `RunnersMemberRecord` also give each entry its time: the time it's added, read
after the call it rests on replied and after the record was read, so an entry is never timed before
one it follows. The time an entry is given before that, a step's or a report's, is only for working
out what's due.
"""

import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from sds.identity_and_secrets.outbound import Reply, Sender
from sds.instance.wiring import RecordOfWork
from sds.modules.bitwarden.sdk import Sdk
from sds.modules.model_station.contract import Conversation, ModelAnswer, TalksToAModel
from sds.orchestrator.entries import Entry, ModelSendStarted
from sds.record.member_entries import MemberEntry, MemberName
from sds.record.member_record import MemberRecord
from sds.record.work_list import Gist, UnreadWork


class NotTheRunnerError(Exception):
    """This process doesn't hold the record's runner lock, so it doesn't act."""


class EndingError(Exception):
    """The runner is asked to end, so a model's attempt starts no further send."""


class HoldsTheLock(Protocol):
    """What this needs of `sds.record.runner_lock.RunnerLock`."""

    def held(self) -> bool: ...


class Acting:
    def __init__(self, lock: HoldsTheLock) -> None:
        self._lock = lock
        self._ending: threading.Event | None = None
        self.lost = False

    def begin(self, ending: threading.Event) -> None:
        """The lock is taken, so this process may act. `ending` is set when the lock is lost."""
        self._ending = ending

    @property
    def is_ending(self) -> bool:
        return self._ending is not None and self._ending.is_set()

    def may_act(self) -> bool:
        if self._ending is None:
            return False
        if self.lost or not self._lock.held():
            self.lost = True
            self._ending.set()
        return not self.lost

    def check(self) -> None:
        if not self.may_act():
            raise NotTheRunnerError("this process doesn't hold the record's runner lock")


class RunnersRecord:
    """Meets `sds.instance.wiring.RecordOfWork`."""

    def __init__(self, record: RecordOfWork, acting: Acting, clock: Callable[[], datetime]) -> None:
        self._record = record
        self._acting = acting
        self._clock = clock

    def entries(self, work: str) -> Sequence[Entry]:
        return self._record.entries(work)

    def works(self) -> Sequence[str]:
        return self._record.works()

    def opening(self, work: str) -> Entry | None:
        return self._record.opening(work)

    def gists[T](
        self, gist: Gist[T], named: Callable[[str], bool] | None = None
    ) -> Mapping[str, T | UnreadWork]:
        return self._record.gists(gist, named)

    def add(self, entry: Entry) -> None:
        """A send to a model starts with its entry, so refusing the entry refuses the send. Asked
        to end, a long attempt ends there, with every send it made settled."""
        if isinstance(entry, ModelSendStarted) and self._acting.is_ending:
            raise EndingError("the runner is asked to end")
        self._acting.check()
        self._record.add(replace(entry, at=self._clock()))


class RunnersMemberRecord:
    """Meets `sds.record.member_record.MemberRecord`."""

    def __init__(self, record: MemberRecord, acting: Acting, clock: Callable[[], datetime]) -> None:
        self._record = record
        self._acting = acting
        self._clock = clock

    def entries(self, member: MemberName) -> Sequence[MemberEntry]:
        return self._record.entries(member)

    def add(self, entry: MemberEntry) -> None:
        self._acting.check()
        self._record.add(replace(entry, at=self._clock()))


class RunnersModel:
    """Meets `TalksToAModel`."""

    def __init__(self, model: TalksToAModel, acting: Acting) -> None:
        self._model = model
        self._acting = acting

    def send(self, conversation: Conversation, /, *, most_cost: int | None = None) -> ModelAnswer:
        self._acting.check()
        return self._model.send(conversation, most_cost=most_cost)


def runners_sender(sender: Sender, acting: Acting) -> Sender:
    """`sender`, asked only while this process may act: each try of a request is asked anew."""

    def send(*given: Any) -> Reply:
        acting.check()
        return sender(*given)

    return send


def runners_sdk(sdk: Callable[[str, str], Sdk], acting: Acting) -> Callable[[str, str], Sdk]:
    """What builds Bitwarden's SDK, with each call refused unless this process may act."""
    return lambda api, identity: _RunnersSdk(sdk(api, identity), acting)


class _RunnersSdk:
    """Meets `Sdk`."""

    def __init__(self, sdk: Sdk, acting: Acting) -> None:
        self._sdk = sdk
        self._acting = acting

    def login(self, access_token: str) -> object:
        self._acting.check()
        return self._sdk.login(access_token)

    def get(self, secret_id: str) -> object:
        self._acting.check()
        return self._sdk.get(secret_id)

    def update(
        self,
        organization_id: str,
        secret_id: str,
        key: str,
        value: str,
        note: str,
        project_ids: list[UUID],
    ) -> object:
        self._acting.check()
        return self._sdk.update(organization_id, secret_id, key, value, note, project_ids)

    def list_secrets(self, organization_id: str) -> object:
        self._acting.check()
        return self._sdk.list_secrets(organization_id)

    def create(
        self, organization_id: str, key: str, value: str, note: str, project_ids: list[UUID]
    ) -> object:
        self._acting.check()
        return self._sdk.create(organization_id, key, value, note, project_ids)

    def delete(self, secret_ids: list[str]) -> object:
        self._acting.check()
        return self._sdk.delete(secret_ids)
