"""A module's station for the member a work names: built at each call from the record's first entry
for the work and that member's repository."""

from typing import cast

import pytest

from sds.instance.member_stations import (
    EachMembersStation,
    MemberRepository,
    ReadsRepositories,
)
from sds.modules.github.repository import Repository
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, ModuleCall, Reply
from sds.orchestrator.entries import Requested
from sds.orchestrator.stages import Stage
from sds.record.member_entries import MemberName
from tests.instance.run.conftest import START, RecordOfWork

ACTOR = Actor(ActorKind.MODULE, "github")
REPOSITORY = MemberRepository(Repository("client-a", "app"), "client-a-app")


class Tokens:
    def github_token(self, resource, expected, now):
        raise AssertionError("no token is asked for while building")


class Repositories:
    def __init__(self):
        self.asked = []

    def repository_of(self, member):
        self.asked.append(member)
        return REPOSITORY


def _asking(work="work-a"):
    call = ModuleCall(name="call-1", ask="{}", module="github")
    return Asked(work=work, stage=Stage.MAKE, round=1, call=call)


def _record(member="app"):
    record = RecordOfWork()
    record.add(
        Requested(
            work="work-a",
            stage=Stage.INTAKE,
            round=1,
            by=Actor(ActorKind.PERSON_AT_THE_CLIENT, "person-a"),
            at=START,
            text="Update left-pad.",
            client="client-a",
            member=member,
        )
    )
    return record


def test_the_station_is_built_for_the_works_member_and_its_reply_given():
    built = []

    class Built:
        def __init__(self, token):
            built.append(token)

        def call(self, asked):
            return Reply(by=ACTOR, data="read")

    repositories = Repositories()
    station = EachMembersStation(Built, _record(), repositories, Tokens(), lambda: START)
    reply = station.call(_asking())
    assert reply is not None
    assert reply.data == "read"
    [token] = built
    assert (token.member, token.repository, token.resource) == (
        "app",
        REPOSITORY.repository,
        REPOSITORY.resource,
    )
    assert repositories.asked == [MemberName(client="client-a", name="app")]


def never(token):
    raise AssertionError("built")


def test_a_work_with_no_entry_is_refused_and_nothing_is_built():
    station = EachMembersStation(never, RecordOfWork(), Repositories(), Tokens(), lambda: START)
    with pytest.raises(LookupError):
        station.call(_asking())


def test_a_repository_of_another_shape_is_refused():
    class Wrong:
        def repository_of(self, member):
            return ("client-a", "app")

    wrong = cast(ReadsRepositories, Wrong())
    station = EachMembersStation(never, _record(), wrong, Tokens(), lambda: START)
    with pytest.raises(ValueError):
        station.call(_asking())
