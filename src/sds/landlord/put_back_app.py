"""Puts an app that `move_app` moved, or began to, back as it was, from whatever state its record
gives. It's for before the client's member is onboarded to the app: after that, an instance goes by
the records this removes. The landlord can't see an instance's record, so the caller has to say that
the member isn't onboarded, each time it's run, or nothing is done. Nor is an app put back that the
landlord builds now: its own way back comes first (`move_build`).

A move that's only `prepared` changed nothing but the landlord's records. So the app, its pin, and
its databases are left as they are, and it goes on at 4.

1. It writes `putting_back`, so the landlord leaves the app's containers alone, and puts each
   database on the shared network too.
2. It deploys the commit the app ran before, unless the app stands well on the shared network
   already, and waits until it does. The hosting starts that container there, and the new app
   needn't be well for it. It never deploys over another commit, which someone else deployed since:
   once that one stands well on the shared network, the app is back.
3. It sets the hosting's pin to what it was.
4. It writes `put_back`. Only then does it take the databases off the client's network, and remove
   the landlord's records of the app and its databases as the client's, naming each first (rule 25).

Run again after it was stopped anywhere, it does what's left (rule 21).
"""

from typing import Final

from sds.landlord.app_standing import runs_another_commit, why_not_standing
from sds.landlord.build_moves import State as BuildState
from sds.landlord.build_moves import build_moves_of
from sds.landlord.created import UUID, read_records
from sds.landlord.journal import CLIENT
from sds.landlord.logs import log
from sds.landlord.move_checks import MoveRefused
from sds.landlord.move_records import pin_before
from sds.landlord.move_shown import the_move_of
from sds.landlord.move_steps import HeldUp, MoveSteps, databases_of, shared_network_of
from sds.landlord.moves import Move, State
from sds.landlord.take_over_run import CouldntCheck

NOT_ONBOARDED: Final = "--not-onboarded"


def put_back(steps: MoveSteps, client: str, app: str, not_onboarded: bool) -> str:
    """Puts `client`'s `app` back, for a caller that holds the takeover's lock; what was done.
    `not_onboarded` is the caller's word that no member of the client's is onboarded to the app."""
    if not not_onboarded:
        raise MoveRefused(
            "an app is never put back once its member is onboarded, and this can't see whether it "
            f"is: look, and give {NOT_ONBOARDED} if it isn't"
        )
    check_coolify_builds(steps, client, app)
    move = the_move_of(steps.records.read(), client, app)
    pin, shared = pin_before(move), shared_network_of(move)
    log(
        "what the put-back will do",
        client=client,
        app=app,
        commit=move.record["commit"],
        pin=pin,
        databases=[each.uuid for each in databases_of(move)],
        joins=shared,
        leaves=move.apps_network,
        removes_records_of=[each["name"] for each in move.record["resources"]],
    )
    if move.state is State.PREPARED:
        move = steps.records.write(State.PUT_BACK, move.record)
    elif move.state is not State.PUT_BACK:
        move = steps.records.write(State.PUTTING_BACK, move.record)
        _bring_back(steps, move, pin, shared)
        move = steps.records.write(State.PUT_BACK, move.record)
    _take_off(steps, move, shared)
    _forget(steps, move)
    return f"the app's move is put back, and it's left on {shared}"


def check_coolify_builds(steps: MoveSteps, client: str, app: str) -> None:
    """`MoveRefused` for an app that has gone to the landlord's build, or is on its way there or
    back: another application runs in place of `app`, which this would start again."""
    for each in build_moves_of(steps.landlord.launches.journal, client):
        if each.old == app and each.state is not BuildState.BACK:
            raise MoveRefused(
                f"the app has a move to the landlord's build, {each.app}: take it back with"
                " move_build first"
            )


def _bring_back(steps: MoveSteps, move: Move, pin: str, shared: str) -> None:
    for each in databases_of(move):
        found = steps.database(each)
        if shared not in found.networks:
            log("a database is put on the shared network", database=each.uuid, joins=shared)
            steps.docker.connect(found.id, shared)
    # One that this move started, or that a run of this before it did.
    steps.wait_for_the_deployment(move)
    if why_not_standing(steps.docker, move, shared) is not None:
        if runs_another_commit(steps.docker, move):
            raise HeldUp(
                "someone deployed another commit than the move's, and this doesn't deploy over it: "
                "deploy the commit it should run in the hosting, and run this again"
            )
        steps.deploy(move)
        steps.wait_for_the_deployment(move)
    steps.wait_until_it_stands(move, shared)
    log("the app's pin is set to what it was", app=move.app, pin=pin)
    steps.landlord.hosting.pin(move.app, pin)


def _take_off(steps: MoveSteps, move: Move, shared: str) -> None:
    """Takes each database off the client's network, unless another move of the client's may need it
    there."""
    moves = steps.records.read()
    for each in databases_of(move):
        found = steps.database(each)
        if move.apps_network not in found.networks:
            continue
        needed = any(each.uuid in {one.uuid for one in other.resources} for other in moves.held)
        if needed or moves.is_unsure_of(move.client) or shared not in found.networks:
            raise CouldntCheck(f"the database {each.uuid} may still be needed on its network")
        log("a database leaves the client's network", database=each.uuid, leaves=move.apps_network)
        steps.docker.disconnect(found.id, move.apps_network)


def _forget(steps: MoveSteps, move: Move) -> None:
    """Removes the landlord's records of the move's own resources, and no other of their names."""
    journal = steps.landlord.launches.journal
    records = read_records(journal)
    created, names = records.whole, {each["name"] for each in move.record["resources"]}
    if damaged := sorted(names & set(records.damaged)):
        raise CouldntCheck(f"the landlord's record of {', '.join(damaged)} is damaged")
    for each in move.record["resources"]:
        record, name = created.get(each["name"], {}), each["name"]
        if (record.get(CLIENT), record.get(UUID)) != (move.client, each["uuid"]):
            continue
        log("the landlord's record of a resource is removed", client=move.client, name=name)
        journal.remove_created(move.client, name)
