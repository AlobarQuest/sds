"""Holds the networks that each takeover's move names (`moves`). The hosting makes each new
container of an app or a database on its own shared network alone, so the landlord puts it on the
client's each time one starts:

| State | The app's containers | Each database's |
|---|---|---|
| `prepared`, `put_back` | left | left |
| `moving` | swapped, but none in `old_containers` | also on the client's |
| `moved` | swapped | swapped |
| `putting_back` | left | also on the client's |

A swap takes a container off the network it leaves, and puts it on the client's at once. It starts
only once the client's network is known to exist, and a join that fails is tried again at once.
Nothing here puts a container on a hosting network. A database that two of a client's moves name
stays on both networks until both apps have moved, and one whose client may have a damaged record
stays on both until that's mended (`Moves.leaves`).

It goes on while the Warden's stop is set: it only keeps an app that runs beside its database, and
ending that could cut the two apart.

`hold_on_schedule` runs on a thread of its own. While a record holds something, it opens Docker's
events (`docker_events`), then looks at every container the records name, and then holds each that
starts, for `PASS_EVERY_S` seconds; and then again. So one that starts during the look is in the
events, and one that started while the landlord was down is found by the look. When
Docker gives no events, it looks every `LOOK_EVERY_S` seconds. While no record holds anything, it
reads the records alone, as often, and asks Docker nothing.

A container is touched only when its label is exactly the resource's uuid, its name is one the
hosting gives that uuid's (`is_held_as`), and it isn't a preview (rule 25). `moves` refuses a
uuid another client holds. One with the label and another name is left and said, since it may be the
app's.

After an app's swap the proxy reads Docker again (`wake_proxy`); and once after the landlord starts,
since the last landlord may have stopped between the two.

Each read of the records, and what's done for them, holds the records' one lock (`moves_held`),
since what writes a record is another process.

A hold that failed, or a damaged record, is logged once, and `look` gives failed until a look finds
it gone. The heartbeat alone reads that (`readiness.health_of`): it refuses no ask.
"""

import re
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
from typing import Final

from sds.checks.result import Answer, Result
from sds.landlord.client_list import ClientList
from sds.landlord.coolify_labels import (
    APP_LABEL,
    DATABASE_LABEL,
    NOT_A_PREVIEW,
    PREVIEW_LABEL,
)
from sds.landlord.created import APP, DATABASE
from sds.landlord.launches import Launches
from sds.landlord.logs import log
from sds.landlord.moves import Move, Moves, Resource, is_a_sha256, moves_held, read_moves
from sds.landlord.place_secret import PREVIEW
from sds.landlord.schedule import why
from sds.landlord.vendors import Container, Docker, VendorFailed
from sds.landlord.wake_proxy import wake_proxy

MOVES_HELD: Final = "moves_held"
CHECK: Final = "the hold of the moves' networks"
PASS_EVERY_S: Final = 30.0
LOOK_EVERY_S: Final = 1.0
STALE_AFTER_S: Final = 300.0
# What the hosting puts after an app's uuid in its container's name: the deployment's time, which an
# older one gave in digits alone.
A_TIME: Final = r"-(?:[0-9]{8}T[0-9]{6}|[0-9]+)"
LABELS: Final = {APP: APP_LABEL, DATABASE: DATABASE_LABEL}

# Docker's events for so many seconds: the id of each container that starts.
type Starts = Callable[[float], AbstractContextManager[Iterator[str]]]


class MoveHolder:
    def __init__(
        self,
        state: Path,
        clients: ClientList,
        launches: Launches,
        starts: Starts,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self._state = state
        self._clients = clients
        self._launches = launches
        self._starts = starts
        self._now = now
        self._begun = now()
        self._last: float | None = None
        self._problems: tuple[str, ...] = ()
        self._wake_due = True

    def hold_on_schedule(self) -> None:
        """One look and the events after it, or, while no record holds anything, a read alone."""
        try:
            if not self._launches.journal.move_files():
                self._found(())
                return
            with self._held() as moves:
                holds = bool(moves.held)
            if not holds:
                self._found(moves.damaged)
                return
            self._look_and_listen()
        except Exception as error:
            # Not swallowed: logged, and failed in `look`; the next look, a second later, tries
            # again.
            self._found(("; ".join(why(error).values()),))

    def _look_and_listen(self) -> None:
        looked = False
        try:
            with self._starts(PASS_EVERY_S) as started:
                looked = True
                # What's newly wrong is looked at again at once, not once the events end.
                if self._found(self._hold_everything()):
                    return
                for container in started:
                    if failed := self._hold_started(container):
                        self._found((*self._problems, *failed))
                        return
        except VendorFailed as error:
            # Not swallowed: said. With no events, a look each second is what holds.
            problems = self._problems if looked else self._hold_everything()
            self._found((*problems, str(error)))

    def look(self) -> Result:
        """What the last look found. This asks nothing."""
        since = self._begun if self._last is None else self._last
        if self._now() - since > STALE_AFTER_S:
            reason = f"{CHECK}: it hasn't finished in the last {STALE_AFTER_S:.0f} seconds"
            return Result(CHECK, Answer.FAILED, reason)
        if self._last is None:
            return Result(CHECK, Answer.COULDNT_CHECK, f"{CHECK}: it hasn't run yet")
        if self._problems:
            return Result(CHECK, Answer.FAILED, f"{CHECK}: {'; '.join(self._problems)}")
        return Result(CHECK, Answer.PASSED)

    def _found(self, problems: tuple[str, ...]) -> bool:
        """Keeps `problems` as what's wrong now, and logs each new one; whether there's one."""
        problems = tuple(dict.fromkeys(problems))
        new = [each for each in problems if each not in self._problems]
        for each in new:
            log("a move's networks aren't held", reason=each)
        self._problems, self._last = problems, self._now()
        return bool(new)

    @contextmanager
    def _held(self) -> Iterator[Moves]:
        """The records, read under the lock, which is held until this ends."""
        with moves_held(self._state):
            yield read_moves(self._launches.journal, self._clients)

    def _hold_everything(self) -> tuple[str, ...]:
        """Holds every running container the records name; each thing wrong."""
        docker = self._launches.docker
        with self._held() as moves:
            problems = list(moves.damaged)
            for move, resource in _joined(moves):
                try:
                    listed = docker.containers(f"{LABELS[resource.kind]}={resource.uuid}")
                except VendorFailed as error:
                    # Not swallowed: said, and the rest are still held.
                    problems.append(f"the {resource.kind} {resource.uuid} can't be read: {error}")
                    continue
                for container in listed:
                    problems += self._hold(moves, move, resource, container)
        return (*problems, *self._wake(moves))

    def _hold_started(self, container: str) -> tuple[str, ...]:
        """Holds the container with the id `container`, when a record names it; what's wrong."""
        with self._held() as moves:
            found = self._launches.docker.inspect(container)
            if found is None:
                # It has gone, so there's nothing to hold.
                return ()
            problems = [
                problem
                for move, resource in _joined(moves)
                for problem in self._hold(moves, move, resource, found)
            ]
        return (*problems, *self._wake(moves))

    def _hold(
        self, moves: Moves, move: Move, resource: Resource, container: Container
    ) -> Sequence[str]:
        if not container.running or not _is_labelled(container, resource):
            return ()
        if is_a_preview(container, resource):
            return ()
        if not is_held_as(container, resource):
            return (f"{container.name} has the label of {resource.uuid} and isn't named for it",)
        try:
            if not is_a_sha256(container.id):
                raise VendorFailed("Docker gives no id for it")
            if resource.kind == APP and move.is_old(container.id):
                return ()
            leaves = resource.leaves if moves.leaves(resource) else None
            if _put_on(self._launches.docker, container, move.apps_network, leaves):
                self._wake_due = self._wake_due or resource.kind == APP
        except VendorFailed as error:
            # Not swallowed: said, and the rest are still held.
            return (f"{container.name} can't be put on {move.apps_network}: {error}",)
        return ()

    def _wake(self, moves: Moves) -> tuple[str, ...]:
        """Has the proxy read Docker again when that's due and a record holds an app; what's
        wrong, and then it's still due."""
        if not self._wake_due or not any(each.holds_the_app for each in moves.whole):
            return ()
        try:
            wake_proxy(self._launches)
        except VendorFailed as error:
            # Not swallowed: said, and the next look tries again.
            return (f"the proxy can't be made to read Docker again: {error}",)
        self._wake_due = False
        return ()


def _joined(moves: Moves) -> Iterator[tuple[Move, Resource]]:
    return (
        (move, resource)
        for move in moves.held
        for resource in move.resources
        if move.joins(resource)
    )


def _is_labelled(container: Container, resource: Resource) -> bool:
    return container.labels.get(LABELS[resource.kind]) == resource.uuid


def is_a_preview(container: Container, resource: Resource) -> bool:
    labelled = container.labels.get(PREVIEW_LABEL, NOT_A_PREVIEW) != NOT_A_PREVIEW
    return labelled or container.name.startswith(resource.uuid + PREVIEW)


def is_held_as(container: Container, resource: Resource) -> bool:
    """Whether the container is the resource's by its label and its name both. The name is one the
    hosting gives: the uuid for a database; for an app, the uuid alone, or with the deployment's
    time after it. Any other ending could be another resource's name, which a Compose service's own
    can begin with this uuid."""
    ending = "" if resource.kind == DATABASE else f"(?:{A_TIME})?"
    named = re.fullmatch(re.escape(resource.uuid) + ending, container.name) is not None
    return named and _is_labelled(container, resource)


def _put_on(docker: Docker, container: Container, network: str, leaves: str | None) -> bool:
    """Puts the container on `network`, off `leaves` first when one is given; whether anything
    changed."""
    joins, goes = network not in container.networks, leaves in container.networks
    if not joins and not goes:
        return False
    if joins:
        # Raises when there's no such network, before the container is taken off its own.
        docker.subnet_of(network)
    log("a container's networks change", name=container.name, joins=network, leaves=leaves)
    if leaves is not None and goes:
        docker.disconnect(container.id, leaves)
    if joins:
        _join(docker, container, network)
    return True


def _join(docker: Docker, container: Container, network: str) -> None:
    try:
        docker.connect(container.id, network)
    except VendorFailed:
        # Not swallowed: tried again at once, since the container may be on no network now.
        log("a container's join failed, and is tried again", name=container.name, joins=network)
        try:
            docker.connect(container.id, network)
        except VendorFailed:
            found = docker.inspect(container.id)
            # One that has gone, or that's on it by now, is as it should be.
            if found is not None and network not in found.networks:
                raise
