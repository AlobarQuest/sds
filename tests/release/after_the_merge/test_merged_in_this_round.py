"""`merged_in_this_round`: whether this round's write landed. It's false from the record alone while
no try has a reply, and with a reply in, it's read on Release's own path and raises what the stage
raises."""

import pytest

from sds.modules.github.files_changed_call import MODULE
from sds.orchestrator.calls import Reply
from sds.release.stage import (
    CouldntCheckError,
    NotAcceptedError,
    NotByTheModuleError,
    NotReleasableError,
    merged_in_this_round,
)
from tests.release.conftest import (
    ANSWERS,
    BY_NEITHER,
    CLIENT,
    MODULE_ACTOR,
    AtRelease,
    put_reply,
)

LANDED = ["done", "already there"]
NOT_LANDED = [name for name in ANSWERS if name not in LANDED]


@pytest.mark.parametrize("name", LANDED)
def test_a_merge_the_module_says_landed_is_merged(name):
    assert merged_in_this_round(AtRelease().reply(put_reply(ANSWERS[name])).given()) is True


def test_no_reply_yet_isnt_merged():
    assert merged_in_this_round(AtRelease().given()) is False


@pytest.mark.parametrize("name", NOT_LANDED)
def test_an_answer_that_didnt_land_isnt_merged(name):
    assert merged_in_this_round(AtRelease().reply(put_reply(ANSWERS[name])).given()) is False


def test_a_couldnt_check_asked_again_whose_next_try_has_no_reply_isnt_merged():
    at = AtRelease().reply(put_reply(ANSWERS["couldn't check"]))
    assert merged_in_this_round(at.given()) is False


def test_a_reply_from_another_round_isnt_merged():
    at = AtRelease(round=2).reply(put_reply(ANSWERS["done"]), round=1)
    assert merged_in_this_round(at.given()) is False


NOTHING_READ_BEFORE_A_REPLY = {
    "no acceptance": AtRelease(accepted=BY_NEITHER),
    "nothing made": AtRelease(made=None),
    "no first entry": AtRelease(first=None),
}


@pytest.mark.parametrize(
    "at", NOTHING_READ_BEFORE_A_REPLY.values(), ids=NOTHING_READ_BEFORE_A_REPLY.keys()
)
def test_with_no_reply_nothing_else_is_read(at):
    assert merged_in_this_round(at.given()) is False


def test_with_a_reply_in_it_raises_what_release_raises_for_no_acceptance():
    at = AtRelease(accepted=BY_NEITHER).reply(put_reply(ANSWERS["done"]))
    with pytest.raises(NotAcceptedError):
        merged_in_this_round(at.given())
    at.raised(NotAcceptedError)


def test_with_a_reply_in_it_raises_what_release_raises_for_nothing_made():
    at = AtRelease(made=None).reply(put_reply(ANSWERS["done"]))
    with pytest.raises(NotReleasableError):
        merged_in_this_round(at.given())
    at.raised(NotReleasableError)


def test_a_persons_reply_raises_as_release_does():
    at = AtRelease().reply(put_reply(ANSWERS["done"], by=CLIENT), stood_in_for=MODULE)
    with pytest.raises(NotByTheModuleError) as raised:
        merged_in_this_round(at.given())
    assert str(raised.value) == str(at.raised(NotByTheModuleError))


def test_a_reply_that_cant_be_read_raises_as_release_does():
    at = AtRelease().reply(Reply(by=MODULE_ACTOR, data="it landed"))
    with pytest.raises(CouldntCheckError) as raised:
        merged_in_this_round(at.given())
    assert str(raised.value) == str(at.raised(CouldntCheckError))
