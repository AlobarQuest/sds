"""The toolchain station: a call to the toolchain module reads the form of a dependency's spec in
the member's manifest at a commit, through a GitHub reader with a token asked for at that call, and
replies as the module in the text the call reads back. It acts on nothing."""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.health.call import MODULE as HEALTH
from sds.modules.toolchain.npm import SpecForm
from sds.modules.toolchain.spec_form_call import MODULE, ask, read_reply
from sds.modules.toolchain.spec_form_read import SpecFormAnswer, SpecFormRead
from sds.modules.toolchain.station import ToolchainStation
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModelCall, ModuleCall, PersonCall, reply_problem
from sds.orchestrator.stations import Station, Stations
from tests.modules.github.conftest import TIMEOUT, Made
from tests.modules.github.station.conftest import NO_TOKEN, NOW, RESOURCE
from tests.modules.toolchain.conftest import NAME, with_spec
from tests.modules.toolchain.station.conftest import ACTOR, COMMIT, asking, spec_form_call

MARKER = "zz-toolchain-marker"
NOT_FOUND = Reply(404, b'{"message": "Not Found"}')


def test_a_manifest_gives_its_specs_form(station, github):
    Made.on_manifest(github, COMMIT, Made.manifest_contents(with_spec("^1.3.0")))
    asked = spec_form_call()
    reply = station.call(asked)
    assert read_reply(reply.data, asked.call.ask) == SpecFormAnswer(
        SpecFormRead.FORM, form=SpecForm.CARET
    )
    assert (reply.by, reply.acted_on, reply.deleted) == (ACTOR, (), ())
    assert reply_problem(asked, reply) is None


def test_no_manifest_at_a_commit_github_shows_is_no_manifest(station, github):
    Made.on_manifest(github, COMMIT, NOT_FOUND)
    Made.on_commit(github, COMMIT)
    asked = spec_form_call()
    reply = station.call(asked)
    assert read_reply(reply.data, asked.call.ask).answer is SpecFormRead.NO_MANIFEST


def test_the_manifests_text_never_reaches_the_reply(station, github):
    Made.on_manifest(github, COMMIT, Made.manifest_contents(with_spec(f"git+https://{MARKER}")))
    reply = station.call(spec_form_call())
    assert MARKER not in reply.data


def test_with_no_token_the_read_is_couldnt_check_and_nothing_is_sent(station, github, tokens):
    tokens.answer = NO_TOKEN
    asked = spec_form_call()
    reply = station.call(asked)
    assert read_reply(reply.data, asked.call.ask).answer is SpecFormRead.COULDNT_CHECK
    assert github.sent == []


def test_the_token_is_asked_for_the_repository_at_each_call(station, github, tokens):
    station.call(spec_form_call())
    station.call(spec_form_call())
    assert tokens.asked == [(RESOURCE, "example-owner/example-app", NOW)] * 2


def test_the_same_call_again_is_a_fresh_read(station, github):
    Made.on_manifest(
        github,
        COMMIT,
        Made.manifest_contents(with_spec("1.3.0")),
        Made.manifest_contents(with_spec("~1.3.0")),
    )
    asked = spec_form_call()
    first, second = station.call(asked), station.call(asked)
    forms = [read_reply(reply.data, asked.call.ask).form for reply in (first, second)]
    assert forms == [SpecForm.EXACT, SpecForm.TILDE]


@pytest.mark.parametrize(
    "call",
    [
        ModuleCall(name="c", ask=ask(NAME, COMMIT), module=HEALTH),
        PersonCall(name="c", ask=ask(NAME, COMMIT), of=ActorKind.WARDEN),
        ModelCall(name="c", ask=ask(NAME, COMMIT)),
    ],
    ids=["another module", "a person", "a model"],
)
def test_a_call_not_to_the_toolchain_module_is_refused_sending_nothing(station, github, call):
    with pytest.raises(ValueError):
        station.call(asking(call))
    assert github.sent == []


def test_the_station_is_a_station_the_conveyor_takes(outbound, the_repository, github):
    station: Station = ToolchainStation(ACTOR, outbound, the_repository, timeout=TIMEOUT)
    stations = Stations(person=station, model=None, modules={MODULE: station})
    asked = spec_form_call()
    assert stations.taking(asked.call, stations.stands_in_for(asked.call)) is station
    reply = station.call(asked)
    assert reply is not None
    assert reply_problem(asked, reply) is None


@pytest.mark.parametrize(
    "actor", [Actor(ActorKind.INSTANCE, "the instance"), Actor(ActorKind.MODEL, "a model"), None]
)
def test_a_station_replies_only_as_a_module(outbound, the_repository, actor):
    with pytest.raises(ValueError):
        ToolchainStation(actor, outbound, the_repository, timeout=TIMEOUT)


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), True, "5"])
def test_a_timeout_of_another_shape_is_refused_at_construction(outbound, the_repository, timeout):
    with pytest.raises(ValueError):
        ToolchainStation(ACTOR, outbound, the_repository, timeout=timeout)


@pytest.mark.parametrize("repository", ["example-owner/example-app", None])
def test_a_repository_of_another_shape_is_refused_at_construction(outbound, repository):
    with pytest.raises(ValueError):
        ToolchainStation(ACTOR, outbound, repository, timeout=TIMEOUT)
