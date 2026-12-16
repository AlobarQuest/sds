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
# GitHub's own message, which a GitHub refusal's reply holds.
GITHUBS = "Protected branch update failed"

ANSWERS = {
    "done": PutAnswer(ASKED, Put.DONE, CANDIDATE),
    "done at a later tip": PutAnswer(ASKED, Put.DONE, TIP),
    "already there": PutAnswer(ASKED, Put.ALREADY_THERE, TIP),
    "merged": PutAnswer(ASKED, Put.MERGED, TIP, tree=OTHER, candidate_tree=OTHER),
    **{
        f"refused: {why.name}": PutAnswer(ASKED, Put.REFUSED, why=why, reason=f"{MARKER} {why}")
        for why in Why
    },
    "refused: GITHUB, with GitHub's reason": PutAnswer(
        ASKED, Put.REFUSED, why=Why.GITHUB, reason=f"{MARKER} {GITHUBS}", githubs_reason=GITHUBS
    ),
    "couldn't check": PutAnswer(ASKED, Put.COULDNT_CHECK, reason=f"{MARKER} no answer"),
}


def refused_by_github(**changed):
    """A GitHub refusal's reply object, holding GitHub's reason, with `changed` keys replaced."""
    whole = {"answer": Put.REFUSED.value, "commit": None, "why": Why.GITHUB.value}
    return body(**({"githubs_reason": GITHUBS} | whole | changed))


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
