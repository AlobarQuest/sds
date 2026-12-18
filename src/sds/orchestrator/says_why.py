"""An error that says why, in SDS's own words, so an alert can name the reason and not only the
error's type (rule 21).

`why` holds only fixed text SDS wrote, never a secret or anything from outside SDS (rule 23). An
error's own text is never shown, since it can hold a secret; `why` is the one part of an error a
log or an alert may show. `why_raised` finds it on the error or on what caused it, such as the
conveyor's `StageRaisedError` for a stage's own error.
"""


class SaysWhyError(Exception):
    """An error with `why`: SDS's own words for each reason it was raised."""

    def __init__(self, message: str, why: tuple[str, ...]) -> None:
        super().__init__(message)
        self.why = why


def why_raised(error: BaseException) -> tuple[str, ...]:
    """The `why` of `error`, or of the first error in its chain of causes that says why; or
    nothing."""
    passed: set[int] = set()
    seen: BaseException | None = error
    while seen is not None and id(seen) not in passed:
        if isinstance(seen, SaysWhyError):
            return seen.why
        passed.add(id(seen))
        seen = seen.__cause__
    return ()
