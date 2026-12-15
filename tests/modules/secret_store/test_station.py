"""The secret store station: each of the secret store module's calls reaches its landlord ask once,
through the landlord caller, and replies as the module in the text its call reads back. A call
that acted names the member it acted on; a remove also names the launch it deleted."""

import pytest

from sds.identity_and_secrets import deploy_call, launch_call, launch_run_call, set_call
from sds.identity_and_secrets.landlord_deploy import Deploy
from sds.identity_and_secrets.landlord_launch import LAUNCH_KEY, START_KEYS, Remove, Start
from sds.identity_and_secrets.landlord_launch_run import RUN_KEYS, Close, Run
from sds.identity_and_secrets.landlord_replies import MODULE, Refusal
from sds.identity_and_secrets.landlord_set import SetVariable
from sds.modules.health.call import MODULE as HEALTH
from sds.modules.secret_store.station import SecretStoreStation
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModelCall, ModuleCall, PersonCall, reply_problem
from sds.orchestrator.stations import Station, Stations
from tests.identity_and_secrets.landlord.conftest import MERGED, NOW, RESOURCE_NAME
from tests.identity_and_secrets.landlord.launch.conftest import ASKED, LAUNCH
from tests.modules.secret_store.conftest import (
    ACTOR,
    MEMBER,
    RUN,
    asking,
    removing,
    secret_store_call,
)

VARIABLE, VALUE = "FEATURE_FLAG", "on"


def start(station):
    return station.call(secret_store_call(launch_call.start_ask(ASKED)))


def test_the_deploy_is_started_and_acts_on_the_member(station):
    asked = secret_store_call(deploy_call.ask(RESOURCE_NAME, MERGED))
    reply = station.call(asked)
    assert deploy_call.read_reply(reply.data, RESOURCE_NAME, MERGED).answer is Deploy.STARTED
    assert (reply.by, reply.acted_on, reply.deleted) == (ACTOR, (MEMBER,), ())
    assert reply_problem(asked, reply) is None


def test_the_set_is_set_and_acts_on_the_member(station):
    asked = secret_store_call(set_call.ask(RESOURCE_NAME, VARIABLE, VALUE))
    reply = station.call(asked)
    assert set_call.read_reply(reply.data, RESOURCE_NAME, VARIABLE).answer is SetVariable.SET
    assert reply.acted_on == (MEMBER,)


def test_the_start_starts_the_launch_and_acts_on_the_member(station):
    reply = start(station)
    answer = launch_call.read_start_reply(reply.data, ASKED, NOW)
    assert (answer.answer, answer.launch) == (Start.STARTED, LAUNCH)
    assert reply.acted_on == (MEMBER,)


def test_the_run_runs_the_command_in_the_launch(station, landlord):
    start(station)
    reply = station.call(secret_store_call(launch_run_call.run_ask(RUN)))
    answer = launch_run_call.read_run_reply(reply.data, RUN)
    assert (answer.answer, answer.exit_code) == (Run.FINISHED, 0)
    assert landlord.runs[(LAUNCH, 1)]["command"] == list(RUN.command)
    assert reply.acted_on == (MEMBER,)


def test_a_launch_ask_that_deletes_nothing_closes_its_network(station, landlord):
    start(station)
    reply = station.call(secret_store_call(launch_run_call.close_ask(LAUNCH)))
    assert launch_run_call.read_close_reply(reply.data, LAUNCH).answer is Close.CLOSED
    assert LAUNCH in landlord.closed and LAUNCH not in landlord.removed
    assert (reply.acted_on, reply.deleted) == ((MEMBER,), ())


def test_a_launch_ask_that_names_the_launch_to_delete_removes_it(station, landlord):
    start(station)
    asked = removing()
    reply = station.call(asked)
    assert launch_call.read_remove_reply(reply.data, LAUNCH).answer is Remove.REMOVED
    assert landlord.removed == {LAUNCH} and LAUNCH not in landlord.closed
    assert (reply.acted_on, reply.deleted) == ((MEMBER, LAUNCH), (LAUNCH,))
    assert reply_problem(asked, reply) is None


def test_a_refused_ask_acts_on_nothing(station):
    reply = station.call(secret_store_call(deploy_call.ask("not-on-the-list", MERGED)))
    answer = deploy_call.read_reply(reply.data, "not-on-the-list", MERGED)
    assert (answer.answer, answer.refusal) == (Deploy.REFUSED, Refusal.NOT_ON_THE_LIST)
    assert reply.acted_on == ()


def test_a_credential_that_cant_be_read_is_couldnt_check_and_nothing_is_sent(
    station, placed, landlord
):
    placed.raises = OSError("the placed file is gone")
    reply = station.call(secret_store_call(deploy_call.ask(RESOURCE_NAME, MERGED)))
    assert deploy_call.read_reply(reply.data, RESOURCE_NAME, MERGED).answer is Deploy.COULDNT_CHECK
    assert (landlord.sent, reply.acted_on) == ([], ())


@pytest.mark.parametrize(
    "call",
    [
        ModuleCall(name="c", ask=deploy_call.ask(RESOURCE_NAME, MERGED), module=HEALTH),
        PersonCall(name="c", ask=deploy_call.ask(RESOURCE_NAME, MERGED), of=ActorKind.WARDEN),
        ModelCall(name="c", ask=deploy_call.ask(RESOURCE_NAME, MERGED)),
    ],
    ids=["another module", "a person", "a model"],
)
def test_a_call_not_to_the_secret_store_module_is_refused_sending_nothing(station, landlord, call):
    with pytest.raises(ValueError):
        station.call(asking(call))
    assert landlord.sent == []


def test_the_station_is_a_station_the_conveyor_takes(caller):
    station: Station = SecretStoreStation(ACTOR, caller, clock=lambda: NOW)
    stations = Stations(person=station, model=None, modules={MODULE: station})
    asked = secret_store_call(deploy_call.ask(RESOURCE_NAME, MERGED))
    assert stations.taking(asked.call, stations.stands_in_for(asked.call)) is station
    reply = station.call(asked)
    assert reply is not None
    assert reply_problem(asked, reply) is None


@pytest.mark.parametrize(
    "actor", [Actor(ActorKind.INSTANCE, "the instance"), Actor(ActorKind.MODEL, "a model"), None]
)
def test_a_station_replies_only_as_a_module(caller, actor):
    with pytest.raises(ValueError):
        SecretStoreStation(actor, caller, clock=lambda: NOW)


@pytest.mark.parametrize(
    ("landlord_given", "clock"),
    [("landlord.example.test", lambda: NOW), (None, NOW)],
    ids=["a landlord caller", "a clock"],
)
def test_a_landlord_or_clock_of_another_shape_is_refused_at_construction(
    caller, landlord_given, clock
):
    with pytest.raises(ValueError):
        SecretStoreStation(ACTOR, landlord_given or caller, clock=clock)


def test_each_call_the_station_takes_has_its_own_asks_keys():
    keys = [
        deploy_call.ASK_KEYS,
        set_call.ASK_KEYS,
        START_KEYS,
        RUN_KEYS,
        frozenset({LAUNCH_KEY}),
    ]
    assert len(set(keys)) == len(keys)
