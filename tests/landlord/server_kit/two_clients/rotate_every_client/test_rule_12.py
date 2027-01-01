"""Rule 12, its second half: every client's secrets can be rotated, by one command, one client at a
time, each in its own store and record. It stops at the first secret that isn't rotated, and says
which clients it didn't reach."""

import pytest
from kit_record import SETTINGS_FILE

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import CLIENTS_SECRETS, ROTATED, WARDENS_SECRETS
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import SecretToRotate, StageLine, WhyRotate
from sds.orchestrator.stages import Stage
from tests.identity_and_secrets.rotation.conftest import OLD
from tests.landlord.server_kit.two_clients.conftest import FIRST, SECOND
from tests.landlord.server_kit.two_clients.rotate_every_client.conftest import WARDEN

NOT_REACHED = {"answer": "not reached", "work": "", "reason": ""}


def test_rule_12_every_clients_secrets_are_rotated_each_in_its_own_store_and_record(every):
    code, clients, last = every.run()

    assert (code, last["answer"], last["not_reached"]) == (0, "passed", [])
    assert list(clients) == [SECOND, FIRST]
    for name, line in clients.items():
        instance = every[name]
        assert instance.rotated == dict.fromkeys(ROTATED, True)
        assert line["answer"] == "rotated"
        assert [(e["secret"], e["answer"]) for e in line["secrets"]] == [
            (secret, "rotated") for secret in ROTATED
        ]
        assert tuple(each["work"] for each in line["secrets"]) == instance.record.works()
        opened = [each for each in instance.record.kept if type(each) is SecretToRotate]
        assert [each.client for each in opened] == [name] * len(ROTATED)
        assert {each.why for each in opened} == {WhyRotate.THE_WARDEN_ASKED}
        assert {each.by for each in opened} == {Actor(ActorKind.WARDEN, WARDEN)}
        decided = [
            each.line
            for each in instance.record.kept
            if type(each) is StageLine and each.stage is Stage.DECIDE
        ]
        assert len(decided) == len(ROTATED)
        assert all(each.endswith("is covered by house rule 2") for each in decided)


def test_rule_12_one_client_is_rotated_before_the_next_is_asked(every):
    before = every[FIRST].everything()
    asked = every[FIRST].run

    def run(*given):
        assert every[SECOND].rotated == dict.fromkeys(ROTATED, True)
        return asked(*given)

    every[FIRST].run = run
    assert before == every[FIRST].everything()
    assert every.run()[0] == 0


def test_rule_12_a_failed_rotation_leaves_the_next_client_as_it_was_and_not_reached(every):
    change_manager = every[SECOND].flow.world.change_manager
    change_manager.healthy = Answer.FAILED
    change_manager.refuse.add(OLD.reveal())
    before = every[FIRST].everything()

    code, clients, last = every.run()

    assert (code, last["answer"], last["not_reached"]) == (1, "failed", [FIRST])
    failed, *others = clients[SECOND]["secrets"]
    assert (clients[SECOND]["answer"], failed["answer"]) == ("failed", "failed")
    assert failed["reason"] == "it's stuck at Release" and failed["work"]
    assert others == [{"secret": secret} | NOT_REACHED for secret in ROTATED[1:]]
    assert clients[FIRST]["answer"] == "not reached"
    assert clients[FIRST]["secrets"] == [{"secret": secret} | NOT_REACHED for secret in ROTATED]
    assert (every[FIRST].everything(), every[FIRST].asked) == (before, [])
    assert SECOND in last["reason"] and "--ask" in last["person"]


def test_rule_12_a_container_with_another_clients_settings_rotates_nothing_of_either(every):
    boxes = every.clients.server.boxes
    boxes[f"{SECOND}-instance"].files[SETTINGS_FILE] = boxes[f"{FIRST}-instance"].files[
        SETTINGS_FILE
    ]
    before = [every[name].everything() for name in (SECOND, FIRST)]

    code, clients, last = every.run()

    assert before == [every[name].everything() for name in (SECOND, FIRST)]
    assert (code, clients[SECOND]["answer"], last["not_reached"]) == (3, "couldn't check", [FIRST])
    assert "another client" in clients[SECOND]["reason"]
    assert every.clock.seconds == 0


@pytest.mark.parametrize("fails", [False, True])
def test_rule_12_the_runs_line_names_the_secrets_sds_doesnt_rotate(every, fails):
    every[SECOND].answers = [(2, "")] if fails else []
    _, _, last = every.run()
    assert last["only_the_warden_rotates"] == list(WARDENS_SECRETS)
    assert last["only_the_client_rotates"] == list(CLIENTS_SECRETS)
