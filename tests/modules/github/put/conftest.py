"""Made-up commits and a write's answers, for the write's call. Nothing here is real."""

import json

from sds.modules.github.write_answers import Put, PutAnswer, Why

CANDIDATE = "a" * 40
VERIFIED = "b" * 40
OTHER = "c" * 40
TIP = "d" * 40
# Distinctive, so a test can show it never reaches the reply's text.
MARKER = "zz-put-marker-r4"
ASKED = f"put {CANDIDATE} on the default branch at {VERIFIED}"

ANSWERS = {
    "done": PutAnswer(ASKED, Put.DONE, CANDIDATE),
    "done at a later tip": PutAnswer(ASKED, Put.DONE, TIP),
    "already there": PutAnswer(ASKED, Put.ALREADY_THERE, TIP),
    **{
        f"refused: {why.name}": PutAnswer(ASKED, Put.REFUSED, why=why, reason=f"{MARKER} {why}")
        for why in Why
    },
    "couldn't check": PutAnswer(ASKED, Put.COULDNT_CHECK, reason=f"{MARKER} no answer"),
}


def body(**changed):
    """A done reply's object, with `changed` keys replaced; None leaves a key out."""
    whole = {
        "candidate": CANDIDATE,
        "verified": VERIFIED,
        "answer": Put.DONE.value,
        "commit": CANDIDATE,
    }
    whole |= changed
    return json.dumps({key: value for key, value in whole.items() if value is not None})
