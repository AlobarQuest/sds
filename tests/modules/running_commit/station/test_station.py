"""The running-commit station: a call to the running-commit module reads the app once and replies
as the module, in the reply's text the call reads back; any other call is refused before anything
is sent."""

import pytest
from sds.modules.running_commit.station import RunningCommitStation

from sds.identity_and_secrets.outbound import Reply
from sds.modules.health.call import MODULE as HEALTH
from sds.modules.running_commit.answers import Report
from sds.modules.running_commit.call import MODULE, read_reply
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModelCall, ModuleCall, PersonCall, reply_problem
from tests.modules.running_commit.conftest import (
    COMMIT,
    HOST,
    MARKER,
    OTHER_COMMIT,
    PATH,
    TIMEOUT,
    reply_with,
    running,
)
from tests.modules.running_commit.station.conftest import ACTOR, asking, running_commit_call

ASK_WITH_MARKER = f'{{"host": "{HOST}", "path": "{PATH}", "{MARKER}": 1}}'


def test_a_good_body_reads_back_as_the_commit_reported(station, app):
    app.answer(reply_with(running(detail=MARKER)))
    reply = station.call(running_commit_call())
    answer = read_reply(reply.data, HOST, PATH)
    assert answer.answer is Report.REPORTED
    assert answer.commit == COMMIT
    assert MARKER not in reply.data


@pytest.mark.parametrize(
    "app_reply",
    [
        Reply(200, f"not json {MARKER}".encode()),
        reply_with(running(MARKER)),
        reply_with({"other": MARKER}),
        reply_with(running(), status=503),
    ],
    ids=["not JSON", "not a commit", "no field", "not 200"],
)
def test_a_bad_body_reads_back_as_couldnt_check(station, app, app_reply):
    app.answer(app_reply)
    reply = station.call(running_commit_call())
    assert read_reply(reply.data, HOST, PATH).answer is Report.COULDNT_CHECK
    assert MARKER not in reply.data


def test_no_answer_reads_back_as_couldnt_check(station, app):
    app.raises = TimeoutError(MARKER)
    reply = station.call(running_commit_call())
    assert read_reply(reply.data, HOST, PATH).answer is Report.COULDNT_CHECK
    assert MARKER not in reply.data


def test_the_reply_is_by_the_modules_actor_and_acts_on_nothing(station):
    asked = running_commit_call()
    reply = station.call(asked)
    assert reply.by == ACTOR
    assert (reply.acted_on, reply.deleted, reply.cost) == ((), (), 0)
    assert reply_problem(asked, reply) is None


def test_the_same_call_again_is_a_fresh_read(station, app):
    app.answer(reply_with(running()), reply_with(running(OTHER_COMMIT)))
    asked = running_commit_call()
    first, second = station.call(asked), station.call(asked)
    assert read_reply(first.data, HOST, PATH).commit == COMMIT
    assert read_reply(second.data, HOST, PATH).commit == OTHER_COMMIT
    assert len(app.sent) == 2


@pytest.mark.parametrize(
    "call",
    [
        ModuleCall(name="c", ask=ASK_WITH_MARKER, module=HEALTH),
        PersonCall(name="c", ask=ASK_WITH_MARKER, of=ActorKind.WARDEN),
        ModelCall(name="c", ask=ASK_WITH_MARKER),
    ],
    ids=["another module", "a person", "a model"],
)
def test_a_call_not_to_the_running_commit_module_is_refused_sending_nothing(station, app, call):
    with pytest.raises(ValueError) as refused:
        station.call(asking(call))
    assert MARKER not in str(refused.value)
    assert app.sent == []


@pytest.mark.parametrize(
    "text",
    [ASK_WITH_MARKER, f"not json {MARKER}", f'{{"host": "{MARKER}", "path": "{PATH}"}}', ""],
    ids=["another key", "not JSON", "a host that isn't one", "empty"],
)
def test_a_malformed_ask_is_refused_sending_nothing(station, app, text):
    with pytest.raises(ValueError) as refused:
        station.call(asking(ModuleCall(name="c", ask=text, module=MODULE)))
    assert MARKER not in str(refused.value)
    assert app.sent == []


@pytest.mark.parametrize(
    "actor", [Actor(ActorKind.INSTANCE, "the instance"), Actor(ActorKind.MODEL, "a model"), None]
)
def test_a_station_replies_only_as_a_module(outbound, actor):
    with pytest.raises(ValueError):
        RunningCommitStation(actor, outbound, timeout=TIMEOUT)


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), True, "5"])
def test_a_timeout_of_another_shape_is_refused_at_construction(outbound, timeout):
    with pytest.raises(ValueError):
        RunningCommitStation(ACTOR, outbound, timeout=timeout)
