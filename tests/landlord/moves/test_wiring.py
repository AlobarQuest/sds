"""The landlord as its start builds it holds a move's networks on a schedule of its own, over
Docker's events at its socket."""

import json
import threading

from sds.checks.result import Answer
from sds.landlord.__main__ import landlord_from, schedules
from sds.landlord.settings import settings_from
from tests.landlord.conftest import FakeSender
from tests.landlord.moves.conftest import (
    NEW,
    OURS,
    STORE,
    app_container,
    database_container,
    move_record,
)
from tests.landlord.test_settings import GOOD


def test_one_of_its_schedules_holds_what_runs_and_what_starts(world, docker_api):
    settings = settings_from(
        GOOD
        | {
            "SDS_LANDLORD_CLIENTS": str(world.running.paths["clients"]),
            "SDS_LANDLORD_STATE": str(world.state),
            "SDS_LANDLORD_DOCKER_SOCKET": docker_api.path,
        }
    )
    served = landlord_from(settings, FakeSender(), world.docker)
    stop = threading.Event()
    # The schedule runs one pass.
    stop.set()
    [holds] = [
        each
        for each in schedules(settings, served, stop)
        if served.moves.hold_on_schedule in each.args
    ]

    def starts():
        world.runs(app_container())
        yield json.dumps({"Actor": {"ID": NEW}}).encode() + b"\n"

    world.runs(database_container())
    world.place(move_record("moved"))
    docker_api.replies.append((200, starts()))
    holds()
    assert served.moves.look().answer is Answer.PASSED
    assert (world.on(NEW), world.on(STORE)) == ({OURS}, {OURS})
