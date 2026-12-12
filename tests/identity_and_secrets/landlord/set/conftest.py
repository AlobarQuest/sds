"""The set ask's made-up variable and value, the ask itself, and the set call's made-up answers and
malformed replies. Nothing here is real."""

import json

import pytest

from sds.identity_and_secrets.landlord_replies import Refusal
from sds.identity_and_secrets.landlord_set import SetAnswer, SetVariable
from tests.identity_and_secrets.landlord.conftest import RESOURCE_NAME

VARIABLE = "APP_GREETING"
OTHER_VARIABLE = "APP_FAREWELL"
# Joined when the tests run, so no file holds the whole value a test looks for.
VALUE = "-".join(("made", "up", "setting", "value", "q9"))
# Distinctive, so a test can show it never reaches a reason or a reply's text.
MARKER = "zz-set-marker-k4"

ANSWERS = {
    "set": SetAnswer(SetVariable.SET, resource=RESOURCE_NAME, name=VARIABLE),
    **{
        f"refused: {refusal.name}": SetAnswer(SetVariable.REFUSED, refusal=refusal)
        for refusal in Refusal
    },
    "couldn't check": SetAnswer(SetVariable.COULDNT_CHECK, reason=f"{MARKER} the landlord's words"),
}


@pytest.fixture
def set_variable(caller):
    """Asks `caller` to set `name` to `value` on the app named `resource`."""

    def asked(resource: object = RESOURCE_NAME, name: object = VARIABLE, value: object = VALUE):
        return caller.set_variable(resource, name, value)

    return asked


def _reply(answer: object, **changed: object) -> str:
    """A reply's text about the name and variable asked, with `changed` keys added or replaced."""
    return json.dumps({"resource": RESOURCE_NAME, "name": VARIABLE, "answer": answer} | changed)


def malformed(echo: str) -> dict[str, object]:
    """Replies of shapes the call doesn't write, each holding `echo` where it can, by case."""
    done = SetVariable.SET.value
    refused = SetVariable.REFUSED.value
    return {
        "no text": None,
        "a number": 7,
        "bytes": _reply(done).encode(),
        "empty": "",
        "not JSON": f"not json {echo}",
        "an array": json.dumps([echo]),
        "a key given twice": _reply(done)[:-1] + f', "resource": "{echo}"}}',
        "a constant JSON doesn't have": _reply(done)[:-1] + ', "answer": NaN}',
        "no answer": json.dumps({"resource": RESOURCE_NAME, "name": VARIABLE, "status": echo}),
        "an unknown answer": _reply(echo),
        "an answer that isn't text": _reply([echo]),
        "a set with another key": _reply(done, detail=echo),
        "a set that holds the value": _reply(done, value=echo),
        "a set with a refusal": _reply(done, refused=Refusal.NOT_ON_THE_LIST.value),
        "a refusal with none named": _reply(refused),
        "an unknown refusal": _reply(refused, refused=echo),
        "a refusal that isn't text": _reply(refused, refused=[echo]),
        "couldn't check with a reason": _reply(SetVariable.COULDNT_CHECK.value, reason=echo),
        "another name": _reply(done, resource=echo),
        "a name that isn't one": _reply(done, resource=f"{echo} !"),
        "another variable": _reply(done, name=OTHER_VARIABLE),
        "a variable that isn't one": _reply(done, name=f"{echo} !"),
        "a refusal about another name": _reply(
            refused, resource=echo, refused=Refusal.NOT_ON_THE_LIST.value
        ),
    }
