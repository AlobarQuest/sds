"""Rule 30: what arrives from outside is checked before it's used. Change Manager takes an
onboarding from the instance only with exactly its parts, and the fingerprint of the content it came
with, what it creates and what couldn't be read among them."""

import json

import pytest

from sds.change_manager.reading import NotItsForm, one_onboarding_of
from sds.instance.web import wire
from sds.instance.web.record_reply import onboarding_reply
from sds.members_and_directives.onboarding_proposal import encoding_of
from sds.record.member_entries import MemberName
from sds.record.onboardings import ShownOnboarding
from sds.record.samples import onboarding_correction

PROPOSED = onboarding_correction(MemberName(client="client-a", name="app-a"))


@pytest.fixture
def reply():
    return onboarding_reply(ShownOnboarding(proposed=PROPOSED, answer=None))


def test_rule_30_an_onboarding_with_its_parts_and_its_fingerprint_is_taken(reply):
    onboarding = one_onboarding_of(reply, "app-a")
    assert (onboarding.content, onboarding.fingerprint) == (
        PROPOSED.content(),
        PROPOSED.fingerprint,
    )


def test_rule_30_a_branch_port_or_limit_its_fingerprint_doesnt_cover_is_refused(reply):
    for part, value in (("branch", "next"), ("port", 1), ("cpu_millicores", 1), ("memory_mib", 1)):
        content = json.loads(encoding_of(PROPOSED.content()))
        content["creates"]["app"][part] = value
        reply[wire.ONBOARDING][wire.CONTENT] = content
        with pytest.raises(NotItsForm, match="fingerprint"):
            one_onboarding_of(reply, "app-a")


@pytest.mark.parametrize("part", ["creates", "unread"])
def test_rule_30_an_onboarding_whose_part_isnt_whole_is_refused(reply, part):
    reply[wire.ONBOARDING][wire.CONTENT] = PROPOSED.content() | {part: {"app": None}}
    with pytest.raises(NotItsForm, match="parts"):
        one_onboarding_of(reply, "app-a")


def test_rule_30_another_members_onboarding_is_refused(reply):
    with pytest.raises(NotItsForm, match="asked for"):
        one_onboarding_of(reply, "app-b")
