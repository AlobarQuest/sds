"""Whether the record is one this build can run on: every migration the build holds is applied, or
the record is one release ahead, as it is once a release has gone back one step. The instance asks
at its start, and `/health/ready` at each request.

It gives one of three answers (build quality 2). A record that can't be read is couldn't check,
named by the error's type alone, because its message can hold the database's address."""

from typing import Final

from sqlalchemy import Engine

from sds.checks.result import Result
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.record.migrate import Standing, standing

READY_CHECK: Final = "the record is ready"
NOT_READY: Final = {
    Standing.BEHIND: "the record lacks migrations this build needs: run sds-migrate-record",
    Standing.UNKNOWN: "the record's migrations aren't this build's, or the next release's",
}


def record_is_ready(engine: Engine) -> Result:
    return run_check(READY_CHECK, lambda: _ready(engine))


def _ready(engine: Engine) -> Found:
    try:
        with engine.connect() as connection:
            stands = standing(connection)
    except Exception as error:
        # Not swallowed: couldn't check, named by the error's type.
        raise CouldntCheckError(
            f"the record's database or its migrations couldn't be read: {type(error).__name__}"
        ) from None
    problem = NOT_READY.get(stands)
    return Found(1, "record database", problems=() if problem is None else (problem,))
