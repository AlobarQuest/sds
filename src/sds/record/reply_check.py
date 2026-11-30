"""Whether a reply's entry may be added, from what the record holds."""

from collections.abc import Iterable

from sds.orchestrator.calls import Asked, reply_problem
from sds.orchestrator.entries import Called, Entry, Replied


def refusal_of(kept: Iterable[Entry], replied: Replied) -> str | None:
    """Why it's refused, without repeating anything the reply says."""
    called = _called(kept, replied)
    if called is None:
        return "it answers no call in the record"
    if replied.stood_in_for != called.stands_in_for:
        return "it doesn't say what its call says about a module that isn't built"
    asked = Asked(
        work=called.work,
        stage=called.stage,
        round=called.round,
        call=called.call,
        stands_in_for=called.stands_in_for,
    )
    return reply_problem(asked, replied.reply)


def _called(kept: Iterable[Entry], replied: Replied) -> Called | None:
    place = (replied.stage, replied.round, replied.call_name)
    for entry in kept:
        if isinstance(entry, Called) and (entry.stage, entry.round, entry.name) == place:
            return entry
    return None
