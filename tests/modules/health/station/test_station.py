"""The health station: a call to the health module reads the app once and replies as the module,
in the reply's text the call reads back; any other call is refused before anything is sent."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Reply
from sds.modules.health.call import MODULE, read_reply
from sds.modules.health.station import HealthStation
from sds.modules.running_commit.call import MODULE as RUNNING_COMMIT
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModelCall, ModuleCall, PersonCall, reply_problem
from tests.modules.health.conftest import HOST, MARKER, PATH, TIMEOUT, UNPARSEABLE
from tests.modules.health.station.conftest import ACTOR, asking, health_call

ASK_WITH_MARKER = f'{{"host": "{HOST}", "path": "{PATH}", "{MARKER}": 1}}'


@pytest.mark.parametrize(
    ("status", "expected"),
    [(200, Answer.PASSED), (500, Answer.FAILED), (404, Answer.FAILED), (302, Answer.FAILED)],
)
def test_a_reply_reads_back_as_the_reads_answer(station, app, status, expected):
    app.answer(Reply(status, UNPARSEABLE))
    reply = station.call(health_call())
    assert read_reply(reply.data, HOST, PATH).answer is expected
    assert MARKER not in reply.data
    assert len(app.sent) == 1


def test_no_answer_reads_back_as_couldnt_check(station, app):
    app.raises = TimeoutError(MARKER)
    reply = station.call(health_call())
    assert read_reply(reply.data, HOST, PATH).answer is Answer.COULDNT_CHECK
    assert MARKER not in reply.data


def test_the_reply_is_by_the_modules_actor_and_acts_on_nothing(station):
    asked = health_call()
    reply = station.call(asked)
    assert reply.by == ACTOR
    assert (reply.acted_on, reply.deleted, reply.cost) == ((), (), 0)
    assert reply_problem(asked, reply) is None


def test_the_same_call_again_is_a_fresh_read(station, app):
    app.answer(Reply(200, b""), Reply(500, b""))
    asked = health_call()
    first, second = station.call(asked), station.call(asked)
    assert read_reply(first.data, HOST, PATH).answer is Answer.PASSED
    assert read_reply(second.data, HOST, PATH).answer is Answer.FAILED
    assert len(app.sent) == 2


@pytest.mark.parametrize(
    "call",
    [
        ModuleCall(name="c", ask=ASK_WITH_MARKER, module=RUNNING_COMMIT),
        PersonCall(name="c", ask=ASK_WITH_MARKER, of=ActorKind.WARDEN),
        ModelCall(name="c", ask=ASK_WITH_MARKER),
    ],
    ids=["another module", "a person", "a model"],
)
def test_a_call_not_to_the_health_module_is_refused_sending_nothing(station, app, call):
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
        HealthStation(actor, outbound, timeout=TIMEOUT)


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), True, "5"])
def test_a_timeout_of_another_shape_is_refused_at_construction(outbound, timeout):
    with pytest.raises(ValueError):
        HealthStation(ACTOR, outbound, timeout=timeout)
