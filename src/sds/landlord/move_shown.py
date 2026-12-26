"""Prints one move's record, for the Warden to give to `sds-onboard`, which records a member as
onboarded only once its app has moved (`move_app show`). It only reads, and it takes the moves'
records' own lock alone: so it answers while a move or a put-back is under way, with the state that
one has written.

It's one line, a JSON object: the client, the move's `state`, both fingerprints of what the client
approved, the app and its databases, each by its `name` and `uuid`, and `printed_at`. The app can be
put back right after, so a reader takes it for a short time only. With no whole record there's no
such line, and the answer says which it is.
"""

import json
from typing import Any

from sds.landlord.created import APP
from sds.landlord.move_checks import MoveRefused, move_of
from sds.landlord.move_steps import MoveSteps
from sds.landlord.moves import Move, Moves
from sds.landlord.take_over_run import CouldntCheck


def the_move_of(moves: Moves, client: str, app: str) -> Move:
    """The record of the move of `client`'s `app`. `CouldntCheck` when there's none and a damaged
    one may be it; `MoveRefused` when there's none."""
    move = move_of(moves, client, app)
    if move is not None:
        return move
    if moves.is_unsure_of(client):
        raise CouldntCheck(f"a move's record is damaged: {'; '.join(moves.damaged)}")
    raise MoveRefused("no move of the app is recorded for the client")


def show(steps: MoveSteps, client: str, app: str) -> str:
    """Prints the record of the move of `client`'s `app`; what was done."""
    move = the_move_of(steps.records.read(), client, app)
    now = steps.landlord.launches.now()
    print(json.dumps(_shown(move) | {"printed_at": now.isoformat()}), flush=True)
    return f"the record of the app's move is printed: it's {move.state.value}"


def _shown(move: Move) -> dict[str, Any]:
    named = [
        (each["kind"], {"name": each["name"], "uuid": each["uuid"]})
        for each in move.record["resources"]
    ]
    [app] = [each for kind, each in named if kind == APP]
    return {
        "client": move.client,
        "state": move.state.value,
        "list_fingerprint": move.record["list_fingerprint"],
        "proposal_fingerprint": move.record["proposal_fingerprint"],
        "app": app,
        "databases": [each for kind, each in named if kind != APP],
    }
