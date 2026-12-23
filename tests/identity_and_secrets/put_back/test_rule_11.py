"""Rule 11, for a put-back: the log names the instance as who placed the credential again."""

import pytest
from structlog.testing import capture_logs

from sds.identity_and_secrets.landlord_place import Place
from sds.identity_and_secrets.put_back import PutBack
from sds.orchestrator.actors import Actor, ActorKind
from tests.identity_and_secrets.put_back.conftest import INSTANCE
from tests.identity_and_secrets.rotation.conftest import OLD, SECRET


@pytest.mark.parametrize(
    ("trouble", "answer"), [(None, Place.PLACED), ("refuse", Place.REFUSED)], ids=str
)
def test_rule_11_each_place_and_its_answer_is_logged_naming_the_instance(scene, trouble, answer):
    if trouble is not None:
        getattr(scene.world.change_manager, trouble).add(OLD.reveal())

    with capture_logs() as logs:
        scene.put_back.run()

    [placed] = [each for each in logs if each["event"].startswith("the landlord was asked")]
    assert (placed["by"], placed["by_kind"]) == (INSTANCE.name, ActorKind.INSTANCE.value)
    assert (placed["secret"], placed["answer"]) == (SECRET, answer.value)


def test_rule_11_a_place_that_raises_is_logged_with_no_word_of_the_error(scene, monkeypatch):
    def lost(*_asked):
        raise ConnectionError(OLD.reveal())

    monkeypatch.setattr(scene.world.change_manager, "place", lost)
    with capture_logs() as logs, pytest.raises(ConnectionError):
        scene.put_back.run()

    [placed] = [each for each in logs if each["event"].startswith("the landlord was asked")]
    assert (placed["by"], placed["answer"]) == (INSTANCE.name, Place.COULDNT_CHECK.value)
    assert "ConnectionError" in placed["reason"]
    assert OLD.reveal() not in repr(logs)


def test_rule_11_only_an_instance_puts_it_back(scene):
    with pytest.raises(ValueError, match="an instance"):
        PutBack(
            by=Actor(ActorKind.MODULE, "made-up"),
            store=scene.world.vault,
            works=scene.flow.record,
            place=scene.world.change_manager.place,
            container="made-up",
            taken=lambda: pytest.fail("asked"),
            stop=scene.stop,
            turn=scene.turn,
        )
