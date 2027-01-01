"""Moves an app that Coolify builds to the landlord's own build, losing nothing, and serving all the
while; takes it back; and prints where its move stands, changing nothing. Coolify can't change an
application from its own build to an image, so the app gets a new application, and the old one is
stopped and kept. The Warden runs it inside the landlord's own container, as its user
(`docs/operations/move-to-the-landlords-build.md`):

    python -m sds.landlord.move_build move --client <name> --app <the landlord's name for it>
    python -m sds.landlord.move_build show --client <name> --app <the landlord's name for it>
    python -m sds.landlord.move_build put-back --client <name> --app <the landlord's name for it>

It isn't an ask and has no address, so no instance can start one. Nothing here deletes an
application, and nothing touches a database: the app's one is the same, on the same network.

The move goes by its record (`build_moves`):

1. It checks everything, and refuses before it changes anything (`build_move_checks`).
2. It says what it will do (rule 25), and writes `moving`. From then on, until it's at rest, each
   ask that would change the app is couldn't check.
3. It has the hosting make the new application, in the client's own place, and gives it the old
   one's settings and variables, each read back and compared.
4. It builds the very commit that runs, as a deploy does (`app_images`), and waits until the new
   application runs that image, healthy.
5. The new application takes over the domains, the landlord's record of the app, and then its
   place (`build_move_steps`), and the record of where it's built from is kept (`app_sources`).
6. It writes `moved`.

The way back does the same the other way around, at the commit that runs now, with each variable
that was set since, and at the domains that the app has now. The app is then built by Coolify again,
and the new application is stopped and kept: a later move uses it again.

Either can be run again after it was stopped anywhere, and goes on from there (rule 21). Each run
looks first at which of the two applications the hosting still has (`build_move_left`). A move can
be taken back from any state for as long as it has the old one, also when the new one was deleted.
When the old one was deleted, `move` has the new one serve the app, also from a way back that was
begun. What was last set on a deleted one can't be read: the run goes by the move's record, and says
what to look at by hand. When both were deleted, each command is refused. Each holds the lock that
every command that moves an app holds.

The last log line gives the answer, as `move_app`'s does: passed, exit 0; failed, exit 1, when it's
refused, when the Warden's stop is set, or when something has to be put right first; or couldn't
check, exit 3, as when an application isn't up in time. No line holds a setting's value (rule 23).
"""

import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Any, Final

from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.landlord.app_standing import commit_in, containers_of
from sds.landlord.build_move_checks import BuildMoveChecks
from sds.landlord.build_move_left import Left, what_is_left
from sds.landlord.build_move_steps import BuildMoveSteps
from sds.landlord.build_moves import (
    AskUnderWay,
    BuildMove,
    State,
    begun_alone,
    build_move_of,
    with_state,
    write_build_move,
)
from sds.landlord.created import APP, UUID, created_record, read_records
from sds.landlord.journal import CLIENT
from sds.landlord.logs import log
from sds.landlord.move_app import MOVE, PUT_BACK, SHOW, Act, commanded
from sds.landlord.move_checks import MoveRefused
from sds.landlord.move_steps import HeldUp, MoveSteps
from sds.landlord.take_over_run import CouldntCheck, Parser

CHECKS: Final = {
    MOVE: "the app's move to the landlord's build",
    PUT_BACK: "the app's way back to Coolify's build",
    SHOW: "the record of the app's move to the landlord's build",
}
NOT_ANSWERING: Final = "--not-answering"
NOT_MOVED: Final = "no move of the app to the landlord's build is recorded for the client"


def main(arguments: Sequence[str], environment: Mapping[str, str]) -> int:
    return commanded(
        "move to the landlord's build ended",
        CHECKS,
        lambda: _parser().parse_args(arguments),
        _act,
        environment,
    )


def _parser() -> Parser:
    parser = Parser(
        prog="python -m sds.landlord.move_build",
        description="Move an app to the landlord's build, show its move, or take it back",
    )
    each = parser.add_subparsers(dest="what", required=True)
    back = each.add_parser(PUT_BACK, help="have Coolify build the app again")
    back.add_argument(
        NOT_ANSWERING,
        action="store_true",
        help="the app runs and doesn't answer, so go on though it doesn't while both serve",
    )
    move_it = each.add_parser(MOVE, help="have the landlord build the app")
    for one in (move_it, back, each.add_parser(SHOW, help="print its move, and change nothing")):
        one.add_argument("--client", required=True, help="the client whose app it is")
        one.add_argument("--app", required=True, help="the landlord's name for the app")
    return parser


def _act(asked: Any) -> Act:
    if not is_a_name(asked.client) or not is_a_name(asked.app):
        raise CouldntCheck("the client or the app isn't a lowercase name")
    named = {"client": asked.client, "app": asked.app}
    if asked.what == PUT_BACK:
        return partial(put_back, **named, not_answering=asked.not_answering)
    return partial(move if asked.what == MOVE else show, **named)


def show(steps: MoveSteps, client: str, app: str) -> str:
    """Prints the move's record as it's now, changing nothing; what was done."""
    found = _recorded(steps, client, app)
    log(CHECKS[SHOW], **{key: value for key, value in found.record.items() if key != "source"})
    return f"the record says {found.state.value}"


def move(steps: MoveSteps, client: str, app: str) -> str:
    """Moves the app, for a caller that holds the commands' lock; what was done."""
    found = build_move_of(steps.landlord.launches.journal, client, app)
    if found is None or (found.is_at_rest and _serving(steps, found) is None):
        # Never moved, or the landlord's record gives the name to another application since.
        return _Going(steps, _begin(steps, client, app, None)).on()
    left = what_is_left(BuildMoveSteps(steps, found))
    if left.new is not None and found.state is State.MOVED:
        return f"the landlord builds the app already, as the application {left.new}"
    if left.new is not None and not left.has_old:
        return _Going(steps, _begin_without_the_old(steps, found, left.new)).on(old_is_gone=True)
    if left.new_is_gone and found.state is not State.BACK:
        raise MoveRefused(
            f"the hosting doesn't have the new application, {found.new}, any more: run put-back,"
            f" which has the old one, {found.old}, serve the app again"
        )
    if found.state is State.GOING_BACK:
        raise MoveRefused("its way back is under way: finish that first")
    if found.state is State.BACK:
        found = _begin(steps, client, app, found)
    return _Going(steps, found).on()


def put_back(steps: MoveSteps, client: str, app: str, not_answering: bool) -> str:
    """Takes the app back, for a caller that holds the commands' lock; what was done."""
    found = _recorded(steps, client, app)
    left = what_is_left(BuildMoveSteps(steps, found))
    if not left.has_old:
        serves = "serves" if found.state is State.MOVED else "serves once you run move"
        raise MoveRefused(
            f"the hosting doesn't have the old application, {found.old}, any more, so there's no"
            f" way back to it: the new one, {left.new}, {serves}"
        )
    if found.state is State.BACK:
        return f"Coolify builds the app, as the application {found.old}"
    if found.state is not State.GOING_BACK:
        found = _begin_back(steps, found, left)
    return _Going(steps, found).back(not_answering, left)


def _recorded(steps: MoveSteps, client: str, app: str) -> BuildMove:
    found = build_move_of(steps.landlord.launches.journal, client, app)
    if found is None:
        raise MoveRefused(NOT_MOVED)
    return found


def _serving(steps: MoveSteps, found: BuildMove) -> str | None:
    """Which of the two applications the landlord's record of the app names; None for neither."""
    created = read_records(steps.landlord.launches.journal).for_client(found.client)
    record = created.get(found.app, {})
    uuid = record.get(UUID) if record.get(CLIENT) == found.client else None
    return uuid if uuid in (found.old, found.new) else None


def _begin(steps: MoveSteps, client: str, app: str, before: BuildMove | None) -> BuildMove:
    """Checks the app, says what the move will do, and writes `moving`, with no ask of the app under
    way from the first check to the last write."""
    launches = steps.landlord.launches
    try:
        with begun_alone(launches.journal, client, app):
            ready = BuildMoveChecks(steps, client, app).ready(before)
            _say_the_move(BuildMove(ready.record), ready.not_in_the_build)
            steps.check_the_stop(client)
            return write_build_move(launches.journal, launches.now(), ready.record)
    except AskUnderWay as error:
        raise CouldntCheck(str(error)) from None


def _say_the_move(found: BuildMove, not_in_the_build: Sequence[str]) -> None:
    log(
        "what the move to the landlord's build will do",
        client=found.client,
        app=found.app,
        commit=found.commit,
        domains=list(found.domains),
        makes=found.record["named"] if found.new is None else None,
        uses_again=found.new,
        records_in_place_of=found.old,
        stops_and_keeps=found.old,
        variables_the_build_doesnt_get=list(not_in_the_build),
    )


def _begin_without_the_old(steps: MoveSteps, found: BuildMove, new: str) -> BuildMove:
    """Says how the new application takes over from an old one that the hosting doesn't have any
    more, and writes `moving`, whichever way the move went: there's one way left."""
    launches = steps.landlord.launches
    try:
        with begun_alone(launches.journal, found.client, found.app):
            serving = _in_service(steps, found)
            commit = _commit_now(steps, found, serving, is_gone=serving == found.old)
            domains = steps.landlord.hosting.app_domains(new) or found.domains
            log(
                "what the move to the landlord's build will do without the old application",
                client=found.client,
                app=found.app,
                commit=commit,
                domains=list(domains),
                starts=new,
                records=new,
                note=_not_read(found.old),
            )
            steps.check_the_stop(found.client)
            now = {"commit": commit, "domains": list(domains), "new": new, "asked_at": None}
            moving = with_state(found, State.MOVING, **now)
            return write_build_move(launches.journal, launches.now(), moving.record)
    except AskUnderWay as error:
        raise CouldntCheck(str(error)) from None


def _begin_back(steps: MoveSteps, found: BuildMove, left: Left) -> BuildMove:
    """Says what the way back will do, and writes `going_back`, at the commit that runs now and the
    domains that are served now; or those of the move's record, when the application in service is
    gone."""
    launches = steps.landlord.launches
    try:
        with begun_alone(launches.journal, found.client, found.app):
            serving = _in_service(steps, found)
            is_gone = left.new_is_gone and serving == found.new
            commit = _commit_now(steps, found, serving, is_gone=is_gone)
            domains = found.domains if is_gone else _domains_now(steps, serving)
            log(
                "what the way back from the landlord's build will do",
                client=found.client,
                app=found.app,
                commit=commit,
                domains=list(domains),
                starts=found.old,
                records_in_place_of=found.new,
                stops_and_keeps=left.new,
            )
            steps.check_the_stop(found.client)
            now = {"commit": commit, "domains": list(domains)}
            going_back = with_state(found, State.GOING_BACK, **now)
            return write_build_move(launches.journal, launches.now(), going_back.record)
    except AskUnderWay as error:
        raise CouldntCheck(str(error)) from None


def _not_read(gone: str) -> str:
    """What to look at by hand, when the application `gone` was deleted in the hosting."""
    return (
        f"the application {gone} is gone from the hosting, so what was set on it or deployed to it"
        " last couldn't be read, and may be missing: look at the app's variables, settings,"
        " domains, and commit by hand"
    )


def _in_service(steps: MoveSteps, found: BuildMove) -> str:
    serving = _serving(steps, found)
    if serving is None:
        raise CouldntCheck("the landlord's record of the app names neither application of the move")
    return serving


def _domains_now(steps: MoveSteps, serving: str) -> tuple[str, ...]:
    """Each domain that the application in service has, one that was added since the move too."""
    domains = steps.landlord.hosting.app_domains(serving)
    if not domains:
        raise CouldntCheck(f"the application in service, {serving}, has no domain in the hosting")
    return domains


def _commit_now(steps: MoveSteps, found: BuildMove, serving: str, *, is_gone: bool) -> str:
    """The commit that the application in service runs; or, when it runs nothing, the one it would
    start at, or the move's. One that `is_gone` from the hosting can only still run."""
    docker = steps.docker
    stood = [docker.stood(e.id) for e in containers_of(docker, serving) if e.running]
    commits = {commit_in(each.container.image) for each in stood if each is not None}
    if not commits and serving == found.new and not is_gone:
        commits = {commit_in(steps.landlord.hosting.app_image(serving))}
    if len(commits) > 1:
        raise CouldntCheck("the app runs more than one commit: wait for its deployment to end")
    return next(iter(commits), None) or found.commit


@dataclass(frozen=True)
class _Going:
    """A move that its record says is under way, one way or the other."""

    steps: MoveSteps
    found: BuildMove

    def on(self, *, old_is_gone: bool = False) -> str:
        """Does what's left of the move; what was done. When the old application is gone, the new
        one goes on with what it was given until then."""
        found = BuildMoveSteps(self.steps, self.found).with_its_stop_ended()
        by = found.old
        is_switched = _serving(self.steps, found) != by
        serves_still = not is_switched and not old_is_gone
        if serves_still:
            self._check_the_old(found)
            found = BuildMoveSteps(self.steps, found).made()
        doing, to = BuildMoveSteps(self.steps, found), _new_of(found)
        if serves_still:
            doing.give_settings(to)
            doing.give_variables(by, to)
        if serves_still or old_is_gone:
            doing.build(to)
        doing.hand_over(
            to=to,
            by=by,
            switch=lambda: self._switch(found, to),
            by_is_gone=old_is_gone,
            switched=is_switched,
        )
        self._write(found, State.MOVED)
        done = f"the landlord builds the app, as the application {to}, at {found.commit}"
        return f"{done}; {_not_read(by)}" if old_is_gone else done

    def back(self, not_answering: bool, left: Left) -> str:
        """Does what's left of the way back; what was done. When the new application is gone, the
        old one goes on with what it was given until then."""
        to = self.found.old
        found = BuildMoveSteps(self.steps, self.found).with_its_stop_ended()
        found = BuildMoveSteps(self.steps, found).found()
        doing = BuildMoveSteps(self.steps, found)
        if (by := found.new) is not None:
            if left.new_is_gone:
                log("the way back goes on without the new application", note=_not_read(by))
            elif _serving(self.steps, found) == by:
                # Read on each run: one may have been added since the way back began.
                found = doing.write(domains=list(_domains_now(self.steps, by)))
                doing = BuildMoveSteps(self.steps, found)
                doing.give_variables(by, to)
            doing.hand_over(
                to=to,
                by=by,
                switch=lambda: self._switch(found, to),
                asks_first=not not_answering,
                by_is_gone=left.new_is_gone,
                switched=_serving(self.steps, found) == to,
            )
        self._write(found, State.BACK)
        done = f"Coolify builds the app, as the application {to}, at {found.commit}"
        return f"{done}; {_not_read(str(by))}" if left.new_is_gone else done

    def _check_the_old(self, found: BuildMove) -> None:
        """`HeldUp` when the old application was deployed in the hosting, or got other domains,
        since the move began: what was checked then isn't what would move."""
        if set(self.steps.landlord.hosting.app_domains(found.old)) != set(found.domains):
            raise HeldUp(
                "the app's domains aren't those of when its move began: take it back, and start"
                " again"
            )
        docker = self.steps.docker
        stood = [docker.stood(e.id) for e in containers_of(docker, found.old) if e.running]
        if {commit_in(e.container.image) for e in stood if e is not None} - {found.commit}:
            raise HeldUp(
                "the app runs another commit than when its move began: take it back, and start"
                " again"
            )

    def _switch(self, found: BuildMove, to: str) -> None:
        """Has the landlord's record of the app name `to`, and its source say who builds it."""
        landlord = self.steps.landlord
        journal = landlord.launches.journal
        if to == found.new:
            journal.write_app_source(found.client, found.app, dict(found.record["source"]))
        if _serving(self.steps, found) != to:
            log("the landlord's record of the app is switched", app=found.app, to=to)
            landlord.clients.write_created(
                found.app, created_record(found.client, APP, to, *found.limits)
            )
        if to == found.old:
            journal.remove_app_source(found.client, found.app)

    def _write(self, found: BuildMove, state: State) -> None:
        launches = self.steps.landlord.launches
        write_build_move(launches.journal, launches.now(), with_state(found, state).record)


def _new_of(found: BuildMove) -> str:
    if found.new is None:
        raise CouldntCheck("the record of the move doesn't give its new application")
    return found.new


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], os.environ))
