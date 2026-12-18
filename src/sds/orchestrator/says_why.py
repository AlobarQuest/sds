"""An error that says why, in SDS's own words, so an alert can name the reason and not only the
error's type (rule 21).

`why` holds only fixed text SDS wrote, and numbers, never a secret or anything from outside SDS
(rule 23). An error's own text is never shown, since it can hold a secret; `why` is the one part of
an error a log or an alert may show. `why_raised` finds it on the error or on what caused it, such
as the conveyor's `StageRaisedError` for a stage's own error, and `named` says an error for a log
line or an alert: its type, then each reason.

A stage's own error is a `WorkSaysWhyError`: its text is the work, then why. Text a stage was given
from outside its own code, such as a reply's reason, stays in the error's text and out of `why`.
"""


class SaysWhyError(Exception):
    """An error with `why`: SDS's own words for each reason it was raised."""

    def __init__(self, message: str, why: tuple[str, ...]) -> None:
        super().__init__(message)
        self.why = why


class WorkSaysWhyError(SaysWhyError):
    """An error about one work, whose text is the work, `said`, and `detail`, and whose `why` is
    `said` alone, which is fixed words and numbers. `detail`, such as ", because " and a reply's
    reason, is in the text only."""

    def __init__(self, work: str, said: str, detail: str = "") -> None:
        super().__init__(f"{work}: {said}{detail}", (said,))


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


def named(error: BaseException) -> str:
    """`error`'s type, and each reason it says in SDS's own words (`why_raised`); never its text."""
    return type(error).__name__ + "".join(f"; {reason}" for reason in why_raised(error))
