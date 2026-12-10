"""Made-up commits and the head read's answers, for the head read's call. Nothing here is real."""

import json

from sds.modules.github.answers import GitHubAnswer, Read

COMMIT = "a" * 40
HEAD = "b" * 40
OTHER = "c" * 40
# Distinctive, so a test can show it never reaches the reply's text or a reason.
MARKER = "zz-head-marker-r4"

ANSWERS = {
    "the head is the commit": GitHubAnswer("made-up", Read.THE_ANSWER, COMMIT),
    "the head is another commit": GitHubAnswer("made-up", Read.THE_ANSWER, HEAD),
    "couldn't check": GitHubAnswer("made-up", Read.COULDNT_CHECK, reason=f"{MARKER} no answer"),
}


def body(**changed):
    """A reply's object with the answer, with `changed` keys replaced; None leaves a key out."""
    whole = {"commit": COMMIT, "answer": Read.THE_ANSWER.value, "head": HEAD}
    whole |= changed
    return json.dumps({key: value for key, value in whole.items() if value is not None})
