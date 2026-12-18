"""Rule 30, the place ask's part: the landlord's reply is checked before it's used.

Placed is only exactly the container and the secret's name asked; a refusal is only the contract's
one; anything else couldn't check, and none of the reply is used.
"""

import pytest

from sds.identity_and_secrets.landlord_place import PLACED_STATUS, Place
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    Refusal,
)
from sds.identity_and_secrets.landlord_set import NAME_KEY
from tests.identity_and_secrets.landlord.conftest import reply
from tests.identity_and_secrets.landlord.place.conftest import CONTAINER, SECRET_NAME


def _placed(**changes: object) -> dict[str, object]:
    return {RESOURCE: CONTAINER, NAME_KEY: SECRET_NAME} | changes


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (PLACED_STATUS, b"not json"),
        (PLACED_STATUS, b"[]"),
        (PLACED_STATUS, _placed(path="/run/sds/x")),
        (PLACED_STATUS, {RESOURCE: CONTAINER}),
        (PLACED_STATUS, _placed(**{RESOURCE: "client-b-app"})),
        (PLACED_STATUS, _placed(**{NAME_KEY: "other-secret"})),
        (REFUSED_STATUS, {REFUSED_KEY: "not_allowed"}),
        (REFUSED_STATUS, b"forbidden"),
    ],
)
def test_rule_30_a_reply_the_contract_doesnt_give_couldnt_check(place, landlord, status, body):
    landlord.answer(reply(status, body))
    answer = place()
    assert answer.answer is Place.COULDNT_CHECK
    assert (answer.container, answer.name, answer.refusal) == (None, None, None)


def test_rule_30_the_one_refusal_is_refused(place, landlord):
    landlord.answer(reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value}))
    answer = place()
    assert answer.answer is Place.REFUSED
    assert answer.refusal is Refusal.NOT_ON_THE_LIST


def test_rule_30_an_image_that_cant_take_a_placed_secret_is_refused(place, landlord):
    landlord.answer(reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NO_ID_PROGRAM.value}))
    answer = place()
    assert answer.answer is Place.REFUSED
    assert answer.refusal is Refusal.NO_ID_PROGRAM


@pytest.mark.parametrize("refusal", [Refusal.OVER_SHARE, Refusal.NOT_POSTGRES, Refusal.TOO_LARGE])
def test_rule_30_another_asks_refusal_couldnt_check(place, landlord, refusal):
    landlord.answer(reply(REFUSED_STATUS, {REFUSED_KEY: refusal.value}))
    assert place().answer is Place.COULDNT_CHECK
