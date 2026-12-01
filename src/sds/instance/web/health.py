"""Health: whether the process is up and which build it runs, and whether the record is ready.

The paths are Infra Brain 217's for a compose app, which version 1 used: the instance's image and
deployment shape aren't decided yet.

- `/health/live` answers 200 with the build, or `None` when the build is unknown. The key is always
  there, and nothing guesses it. It touches no database.
- `/health/ready` gives one of three answers (build quality 2): ready (200), not ready (503: the
  database answers and the migrations applied aren't this build's), or couldn't check (503: the
  database or the migrations couldn't be read, named by the error's type alone, because its
  message can hold the database's address). A health answer isn't an error, so it has its own
  shape: a status and, when it isn't ready, a reason.
"""

from typing import Final

import structlog
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import Engine

from sds.checks.result import Answer, Result
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.record.migrate import VERSIONS, are_applied

READY_CHECK: Final = "the record is ready"
STATUSES: Final = {
    Answer.PASSED: (200, "ready"),
    Answer.FAILED: (503, "not ready"),
    Answer.COULDNT_CHECK: (503, "couldn't check"),
}
NOT_APPLIED: Final = "the migrations applied to the record's database aren't this build's"

LOG = structlog.get_logger(__name__)


def health_routes(build: str | None, engine: Engine) -> APIRouter:
    if build is not None and (not isinstance(build, str) or not build.strip()):
        raise ValueError("a build is a name, or None when it's unknown")
    routes = APIRouter(prefix="/health")

    @routes.get("/live")
    def live() -> dict[str, str | None]:
        return {"status": "live", "build": build}

    @routes.get("/ready")
    def ready() -> JSONResponse:
        result = readiness(engine)
        status, said = STATUSES[result.answer]
        if result.answer is Answer.PASSED:
            return JSONResponse({"status": said}, status_code=status)
        if result.answer is Answer.COULDNT_CHECK:
            LOG.warning("ready couldn't check", reason=result.reason)
        return JSONResponse({"status": said, "reason": result.reason}, status_code=status)

    return routes


def readiness(engine: Engine) -> Result:
    return run_check(READY_CHECK, lambda: _ready(engine))


def _ready(engine: Engine) -> Found:
    try:
        with engine.connect() as connection:
            applied = are_applied(connection, (VERSIONS,))
    except Exception as error:
        # Not swallowed: couldn't check, named by the error's type. Its message can hold the
        # database's address.
        raise CouldntCheckError(
            f"the record's database or its migrations couldn't be read: {type(error).__name__}"
        ) from None
    if applied is True:
        return Found(1, "record database")
    if applied is False:
        return Found(1, "record database", problems=(NOT_APPLIED,))
    raise CouldntCheckError("whether the migrations are applied gave neither yes nor no")
