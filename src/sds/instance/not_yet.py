"""The person's station, which nothing answers yet: a call to a person, or to a module that isn't
joined, waits for its time limit, and the runner raises it then (rule 21)."""

from sds.orchestrator.calls import Asked, Reply


class NoReplyYet:
    """The person's station, which nothing answers yet: every call waits."""

    def call(self, asked: Asked, /) -> Reply | None:
        return None
