"""Rule 7: only the client sets the client's directives. The record holds a directive, and a
version limit, only as set by a person at the client."""

import pytest

from sds.members_and_directives.kinds_of_change import WITHIN_ITS_MAJOR_VERSION
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.member_entries import MemberName
from sds.record.member_parts import DirectiveSet, VersionLimitSet
from sds.record.samples import NOON

MEMBER = MemberName(client="client-1", name="app-1")
NOT_THE_CLIENT = [kind for kind in ActorKind if kind is not ActorKind.PERSON_AT_THE_CLIENT]


@pytest.mark.parametrize("kind", NOT_THE_CLIENT, ids=lambda kind: kind.value)
def test_rule_7_only_a_person_at_the_client_sets_a_directive(kind):
    by = Actor(kind, "someone")
    with pytest.raises(ValueError, match="can't be by"):
        DirectiveSet(member=MEMBER, kind=WITHIN_ITS_MAJOR_VERSION.name, by=by, at=NOON)
    with pytest.raises(ValueError, match="can't be by"):
        VersionLimitSet(member=MEMBER, dependency="left-pad", below="2.0.0", by=by, at=NOON)


def test_rule_7_a_person_at_the_client_sets_one():
    by = Actor(ActorKind.PERSON_AT_THE_CLIENT, "a person at the client")
    entry = DirectiveSet(member=MEMBER, kind=WITHIN_ITS_MAJOR_VERSION.name, by=by, at=NOON)
    assert entry.by == by
