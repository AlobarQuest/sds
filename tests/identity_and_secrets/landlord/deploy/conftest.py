"""The deploy call's made-up answers and malformed replies. Nothing here is real."""

import json

from sds.identity_and_secrets.landlord_deploy import Deploy, DeployAnswer
from sds.identity_and_secrets.landlord_replies import Refusal
from tests.identity_and_secrets.landlord.conftest import MERGED, RESOURCE_NAME

# Distinctive, so a test can show it never reaches a reason or a reply's text.
MARKER = "zz-deploy-marker-r7"
OTHER_COMMIT = "0" * 40

ANSWERS = {
    "started": DeployAnswer(Deploy.STARTED, resource=RESOURCE_NAME, commit=MERGED),
    **{
        f"refused: {refusal.name}": DeployAnswer(Deploy.REFUSED, refusal=refusal)
        for refusal in Refusal
    },
    "couldn't check": DeployAnswer(Deploy.COULDNT_CHECK, reason=f"{MARKER} the landlord's words"),
}


def _reply(answer: object, **changed: object) -> str:
    """A reply's text about the name and commit asked, with `changed` keys added or replaced."""
    return json.dumps({"resource": RESOURCE_NAME, "commit": MERGED, "answer": answer} | changed)


def malformed(echo: str) -> dict[str, object]:
    """Replies of shapes the call doesn't write, each holding `echo` where it can, by case."""
    started = Deploy.STARTED.value
    refused = Deploy.REFUSED.value
    return {
        "no text": None,
        "a number": 7,
        "bytes": _reply(started).encode(),
        "empty": "",
        "not JSON": f"not json {echo}",
        "an array": json.dumps([echo]),
        "a key given twice": _reply(started)[:-1] + f', "resource": "{echo}"}}',
        "a constant JSON doesn't have": _reply(started)[:-1] + ', "answer": NaN}',
        "no answer": json.dumps({"resource": RESOURCE_NAME, "commit": MERGED, "status": echo}),
        "an unknown answer": _reply(echo),
        "an answer that isn't text": _reply([echo]),
        "a start with another key": _reply(started, detail=echo),
        "a start with a refusal": _reply(started, refused=Refusal.NOT_ON_THE_LIST.value),
        "a refusal with none named": _reply(refused),
        "an unknown refusal": _reply(refused, refused=echo),
        "a refusal that isn't text": _reply(refused, refused=[echo]),
        "couldn't check with a reason": _reply(Deploy.COULDNT_CHECK.value, reason=echo),
        "another name": _reply(started, resource=echo),
        "a name that isn't one": _reply(started, resource=f"{echo} !"),
        "another commit": _reply(started, commit=OTHER_COMMIT),
        "a commit that isn't one": _reply(started, commit=echo),
        "a refusal about another name": _reply(
            refused, resource=echo, refused=Refusal.NOT_ON_THE_LIST.value
        ),
    }
