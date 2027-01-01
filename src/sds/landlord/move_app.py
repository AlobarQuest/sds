"""Moves an app that already runs, with its databases, from the hosting's shared network to its
client's own, once the client has approved the takeover's list (`take_over`); and puts it back
(`put_back_app`); and prints a move's record, changing nothing (`move_shown`). The Warden runs it
inside the landlord's own container, as its user (`docs/operations/take-over.md`), the approval
(`approval_file`) on its standard input:

    python -m sds.landlord.move_app move < <the approval>
    python -m sds.landlord.move_app show --client <name> --app <uuid>
    python -m sds.landlord.move_app put-back --client <name> --app <uuid> --not-onboarded

It isn't an ask and has no address, so no instance can start one. The app and its databases keep
their volumes: nothing here creates or deletes one, or a database.

The move goes by its record's state (`moves`), and the landlord's own process holds the networks
that the record names (`hold_moves`):

1. It checks everything, and refuses before it changes anything (`move_checks`).
2. It says what it will do (rule 25), writes `prepared`, and records the app and its databases as
   the client's, with their limits, which then count toward its share.
3. It writes `moving`, with the app's containers from before, and waits until each database is on
   both networks.
4. It deploys the very commit that runs, and waits until one new container, healthy, is all that
   runs of the app, on the client's network alone, the app answers at its own address, and nothing
   else is connected to its databases.
5. It writes `moved`, waits until the databases have left the shared network, and looks at the app
   once more.

It can be run again after it was stopped anywhere, with the same approval: it goes on from the state
it left, at the commit the record gives (rule 21). It checks again before it deploys, since the move
may have rested since. It holds the takeover's lock throughout, and the
records' lock for each read and write of one alone, always in that order.

Its last log line gives the answer: passed, exit 0; failed, exit 1, when it's refused, when the
Warden's stop is set, or when the app didn't come up; or couldn't check, exit 3. No line holds a
setting's value, a credential, or a tool's own text (rule 23).
"""

import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from typing import Any, Final

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.https_sender import https_sender
from sds.identity_and_secrets.landlord_launch import CPU_KEY, MEMORY_KEY
from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.identity_and_secrets.outbound import Outbound
from sds.landlord.__main__ import landlord_from
from sds.landlord.app_standing import containers_of, new_ones
from sds.landlord.approval_file import Approval, ApprovalError, approval_from
from sds.landlord.clients import ListError
from sds.landlord.created import APP, DATABASE, created_record
from sds.landlord.docker_moving import DockerForMoves
from sds.landlord.journal import JournalError
from sds.landlord.logs import log
from sds.landlord.move_checks import MoveChecks, MoveRefused, Ready, move_of
from sds.landlord.move_shown import show
from sds.landlord.move_steps import SETTLE_SECONDS, HeldUp, MoveSteps, shared_network_of
from sds.landlord.moves import Move, State
from sds.landlord.put_back_app import NOT_ONBOARDED, check_coolify_builds, put_back
from sds.landlord.settings import SettingError, settings_from
from sds.landlord.take_over_run import CouldntCheck, Parser, alone, ended, ended_by_signals
from sds.landlord.vendors import VendorFailed

MOVE: Final = "move"
PUT_BACK: Final = "put-back"
SHOW: Final = "show"
CHECKS: Final = {
    MOVE: "the app's move",
    PUT_BACK: "the app's put-back",
    SHOW: "the record of the app's move",
}

# What a command does on the server; what was done.
type Act = Callable[[MoveSteps], str]


def main(
    arguments: Sequence[str], environment: Mapping[str, str], given: Callable[[], bytes]
) -> int:
    return commanded(
        "takeover move ended",
        CHECKS,
        lambda: _parser().parse_args(arguments),
        lambda asked: _act(asked, given),
        environment,
    )


def commanded(
    event: str,
    checks: Mapping[str, str],
    parse: Callable[[], Any],
    act_of: Callable[[Any], Act],
    environment: Mapping[str, str],
) -> int:
    """Runs what a command's arguments ask for, by `act_of`, on this server's landlord; its exit
    code. The arguments name one of `checks` as `what`, and the first is taken until they're
    read."""
    what = next(iter(checks))
    try:
        with ended_by_signals():
            asked = parse()
            what = asked.what
            act = act_of(asked)
            settings = settings_from(environment)
            docker, sender = DockerForMoves(str(settings.docker_socket)), https_sender()
            landlord = landlord_from(settings, sender, docker)
            outbound = Outbound(sender, sleep=time.sleep)
            steps = MoveSteps(landlord, docker, outbound, settings.state)
            result = answered(steps, checks[what], act, only_reads=what == SHOW)
    except (CouldntCheck, SettingError, ApprovalError) as error:
        # Not swallowed: said as couldn't check. None of the three gives a value.
        result = Result(checks[what], Answer.COULDNT_CHECK, str(error))
    except KeyboardInterrupt:
        # Not swallowed: the record says how far it went, and the answer that it was stopped.
        result = Result(checks[what], Answer.COULDNT_CHECK, "it was interrupted; run it again")
    return ended(event, result)


def _parser() -> Parser:
    parser = Parser(
        prog="python -m sds.landlord.move_app",
        description="Move an app a client approved the takeover of, show its move, or put it back",
    )
    each = parser.add_subparsers(dest="what", required=True)
    each.add_parser(MOVE, help="move the app that the approval on standard input names")
    back = each.add_parser(PUT_BACK, help="put an app back as it was before its move")
    back.add_argument(
        NOT_ONBOARDED,
        action="store_true",
        help="you've looked, and no member of the client's is onboarded to the app",
    )
    for one in (back, each.add_parser(SHOW, help="print an app's move, and change nothing")):
        one.add_argument("--client", required=True, help="the client the app was moved for")
        one.add_argument("--app", required=True, help="the application's uuid in Coolify")
    return parser


def _act(asked: Any, given: Callable[[], bytes]) -> Act:
    if asked.what == MOVE:
        return partial(move, approval=approval_from(given()))
    if not is_a_name(asked.client) or not is_a_name(asked.app):
        raise CouldntCheck("the client or the app isn't a lowercase name")
    if asked.what == SHOW:
        return partial(show_the_move, client=asked.client, app=asked.app)
    return partial(put_back, client=asked.client, app=asked.app, not_onboarded=asked.not_onboarded)


def answered(steps: MoveSteps, check: str, act: Act, *, only_reads: bool) -> Result:
    """The answer of `act`, done while no other command that moves an app runs, unless it only
    reads the record."""
    try:
        if only_reads:
            return Result(check, Answer.PASSED, examined=act(steps))
        with alone(steps.state):
            version = steps.landlord.coolifys_version.look()
            if version.answer is not Answer.PASSED:
                raise CouldntCheck(version.reason)
            return Result(check, Answer.PASSED, examined=act(steps))
    except MoveRefused as error:
        # Not swallowed: refused, with each reason.
        return Result(check, Answer.FAILED, f"refused, and nothing is changed: {error}")
    except HeldUp as error:
        # Not swallowed: it ended before it was done, and the reason says why.
        return Result(check, Answer.FAILED, f"it isn't done: {error}")
    except (CouldntCheck, ListError, JournalError, VendorFailed) as error:
        # Not swallowed: couldn't check, with its reason, which holds no secret.
        return Result(check, Answer.COULDNT_CHECK, str(error))


def show_the_move(steps: MoveSteps, client: str, app: str) -> str:
    """Prints the move's record as it's now, changing nothing; what was done."""
    return show(steps.records.read(), steps.landlord.launches.now(), client, app)


def move(steps: MoveSteps, approval: Approval) -> str:
    """Moves the app, for a caller that holds the takeover's lock; what was done."""
    check_coolify_builds(steps, approval.client, approval.app.uuid)
    moves = steps.records.read()
    found = move_of(moves, approval.client, approval.app.uuid)
    if found is not None and found.state is State.PUTTING_BACK:
        raise MoveRefused("its put-back is under way: finish that first")
    if found is not None and found.state is not State.PUT_BACK and not _is_for(found, approval):
        raise MoveRefused("its move is under way for another approval: put it back first")
    checks = MoveChecks(steps.landlord, steps.docker, steps.outbound)
    if found is None or found.state in (State.PREPARED, State.PUT_BACK):
        found = _begin(steps, approval, checks.ready(approval, moves))
    if found.state is State.MOVING:
        found = _bring_over(steps, checks, approval, found)
    steps.wait_for_the_databases(found, found.apps_network)
    # Looked at on each run, once its databases have left the shared network.
    steps.wait_until_it_stands(found, found.apps_network)
    return f"the app is on {found.apps_network} at {found.record['commit']}"


def _is_to_be_deployed(steps: MoveSteps, moving: Move) -> bool:
    """Whether no run before this one has deployed the app, or none that did has it up."""
    return not steps.is_deploying(moving) and not new_ones(steps.docker, moving)


def _check_again(checks: MoveChecks, approval: Approval, moving: Move) -> None:
    try:
        checks.still_ready(approval, moving)
    except MoveRefused as error:
        raise HeldUp(f"{error}; mend that and run it again, or put the app back") from None


def _is_for(found: Move, approval: Approval) -> bool:
    """Whether the move's record is of this very approval."""
    named = {(each["kind"], each["name"], each["uuid"]) for each in found.record["resources"]}
    asked = {(DATABASE, each.name, each.uuid) for each in approval.databases}
    prints = (found.record["list_fingerprint"], found.record["proposal_fingerprint"])
    return (named, prints) == (
        asked | {(APP, approval.app.name, approval.app.uuid)},
        (approval.list_fingerprint, approval.proposal_fingerprint),
    )


def _begin(steps: MoveSteps, approval: Approval, ready: Ready) -> Move:
    """Writes `prepared`, records what the client gets, and writes `moving`."""
    log(
        "what the move will do",
        client=approval.client,
        app=approval.app.uuid,
        commit=ready.commit,
        databases=[each.uuid for each in approval.databases],
        leaves=ready.leaves,
        joins=ready.apps_network,
        records_as_the_clients=[each.name for each in approval.each],
    )
    steps.check_the_stop(approval.client)
    prepared = steps.records.write(State.PREPARED, _record(steps, approval, ready))
    for each in approval.each:
        kind, limits = _kind(approval, each.uuid), ready.limits[each.uuid]
        if ready.recorded.get(each.name) == limits:
            continue
        steps.landlord.clients.write_created(
            each.name,
            created_record(
                approval.client, kind, each.uuid, limits.cpu_millicores, limits.memory_mib
            ),
            is_new=each.name not in ready.recorded,
        )
    containers = containers_of(steps.docker, approval.app.uuid)
    if [each.id for each in containers if each.running] != [ready.container]:
        raise HeldUp("the app was deployed since it was checked; run it again")
    old = sorted(each.id for each in containers)
    return steps.records.write(State.MOVING, {**prepared.record, "old_containers": old})


def _record(steps: MoveSteps, approval: Approval, ready: Ready) -> dict[str, Any]:
    resources = [
        {
            "kind": _kind(approval, each.uuid),
            "name": each.name,
            "uuid": each.uuid,
            "leaves": ready.leaves,
            CPU_KEY: ready.limits[each.uuid].cpu_millicores,
            MEMORY_KEY: ready.limits[each.uuid].memory_mib,
        }
        for each in approval.each
    ]
    return {
        "client": approval.client,
        "app": approval.app.uuid,
        "list_fingerprint": approval.list_fingerprint,
        "proposal_fingerprint": approval.proposal_fingerprint,
        "commit": ready.commit,
        "started_at": steps.landlord.launches.now().isoformat(),
        "apps_network": ready.apps_network,
        "resources": resources,
        "old_containers": [ready.container],
        "before": ready.before.as_kept(),
    }


def _kind(approval: Approval, uuid: str) -> str:
    return APP if uuid == approval.app.uuid else DATABASE


def _bring_over(steps: MoveSteps, checks: MoveChecks, approval: Approval, moving: Move) -> Move:
    """Brings the app up on the client's network, and writes `moved`. Each deployment is checked
    right before it starts, however long ago the move began."""
    steps.wait_for_the_databases(moving, shared_network_of(moving), moving.apps_network)
    if _is_to_be_deployed(steps, moving):
        _check_again(checks, approval, moving)
        steps.deploy(moving)
    steps.wait_for_the_deployment(moving)
    if not new_ones(steps.docker, moving):
        raise HeldUp(
            "the deployment left no new container running, and the app still runs as before: "
            "look at the deployment in the hosting, then run this again or put the app back"
        )
    steps.wait_until_it_stands(moving, moving.apps_network)
    steps.pace.until(lambda: checks.others_connected(moving), SETTLE_SECONDS)
    steps.check_the_stop(moving.client)
    return steps.records.write(State.MOVED, moving.record)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], os.environ, sys.stdin.buffer.read))
