"""The ask for Change Manager the kit makes from inside the instance's container."""

import json

import pytest
from ask_change_manager import arguments, ask
from kit_derived import instances_settings, read_settings

from sds.identity_and_secrets.landlord_create_change_manager import ChangeManagerAsk
from sds.identity_and_secrets.landlord_create_reply import Create, CreateAnswer
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.instance.the_instances_settings import read_the_instances_settings
from tests.landlord.server_kit.conftest import EXAMPLE, KIT

GIVEN = [
    *("--settings", "/etc/sds/settings.toml", "--network", "sds-testclient-instance"),
    *("--port", "8000", "--cpu-millicores", "150", "--memory-mib", "256"),
]


class Creates:
    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def create_change_manager(self, wanted):
        self.asked.append(wanted)
        return self.answer


@pytest.fixture
def settings(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text(instances_settings(read_settings(EXAMPLE), "landlord-made1", "made2"))
    return read_the_instances_settings(path)


@pytest.mark.parametrize(
    ("answer", "code", "said"),
    [
        (
            CreateAnswer(Create.CREATED, "testclient-change-manager"),
            0,
            {"answer": "created", "reason": ""},
        ),
        (
            CreateAnswer(Create.REFUSED, refusal=Refusal.OVER_SHARE),
            2,
            {"answer": "refused", "reason": Refusal.OVER_SHARE.value},
        ),
        (
            CreateAnswer(Create.COULDNT_CHECK, reason="no answer"),
            3,
            {"answer": "couldn't check", "reason": "no answer"},
        ),
    ],
)
def test_the_ask_is_onboardings_and_its_answer_is_the_landlords(
    settings, capsys, answer, code, said
):
    creates = Creates(answer)
    assert ask(settings, creates.create_change_manager, arguments(GIVEN)) == code
    assert json.loads(capsys.readouterr().out) == said
    assert creates.asked == [
        ChangeManagerAsk(
            "testclient-change-manager",
            "sds-testclient-instance",
            8000,
            150,
            256,
            ("change-manager.example.test",),
        )
    ]


def test_the_kit_gives_the_arguments_the_ask_reads(world):
    world.run()
    [(command, given)] = [
        (command, given)
        for command, given in world.server.commands
        if "--network" in command and command[1] == "exec"
    ]
    assert vars(arguments(command[command.index("-") + 1 :])) == vars(arguments(GIVEN))
    assert given == (KIT / "ask_change_manager.py").read_text()
