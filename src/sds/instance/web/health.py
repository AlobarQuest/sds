"""Health: whether the process is up and which build it runs, and whether the record is ready and
the runner's passes finish.

The paths are Infra Brain 217's for a compose app, which version 1 used: the instance's image and
deployment shape aren't decided yet.

- `/health/live` answers 200 with the build, or `None` when the build is unknown, and gives it again
  in `COMMIT_FIELD`, the model's one field for an app's running commit (D-142), so Watch and report
  and the dev run's check read the instance's commit here. It's built in `every_application`, which
  Change Manager shares.
- `/health/ready` gives one of three answers (build quality 2): ready (200), not ready (503: no
  pass of the runner has finished in time, or the database answers and the migrations applied
  aren't this build's), or couldn't check (503: the runner's first pass hasn't finished yet, or the
  database or the migrations couldn't be read, named by the error's type alone, because its
  message can hold the database's address). A runner that only waits for the record's lock is
  ready, and `runner` says it waits. A health answer isn't an error, so it has its own shape: a
  status, a reason when it isn't ready, and what's known of the runner, each of its lanes, the
  Warden's stop, the alerts, and the heartbeat's address. Those last four don't change the status.
  The runner's part is what it last wrote (`sds.instance.runner_health`), so the answer never waits
  for it, and a runner that's late is the answer with the database not asked.
- `/health/alerts` gives one of three answers: working (200), failing (503: alert-hub hasn't taken
  the last thing sent to it, or an alert that was raised), or couldn't check (503: nothing has been
  sent yet, as in a process that waits for the record's lock). It's apart from ready, so an instance
  whose alerts don't arrive still serves.
"""

from collections.abc import Callable
from typing import Final

import structlog
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import Engine

from sds.checks.result import Answer, Result, combine
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.identity_and_secrets.heartbeat import SetUp
from sds.instance.runner_health import Look
from sds.instance.web.every_application import live_routes
from sds.record.migrate import VERSIONS, are_applied

READY_CHECK: Final = "the record is ready"
READY: Final = "the instance is ready"
NOT_READ: Final = "not read yet"
STATUSES: Final = {
    Answer.PASSED: (200, "ready"),
    Answer.FAILED: (503, "not ready"),
    Answer.COULDNT_CHECK: (503, "couldn't check"),
}
ALERTS_SAID: Final = {
    Answer.PASSED: "working",
    Answer.FAILED: "failing",
    Answer.COULDNT_CHECK: "couldn't check",
}
NOT_APPLIED: Final = "the migrations applied to the record's database aren't this build's"

LOG = structlog.get_logger(__name__)


def health_routes(
    build: str | None,
    engine: Engine,
    alerts: Callable[[], Result],
    runner: Callable[[], Look],
    heartbeat: Callable[[], SetUp],
) -> APIRouter:
    """`alerts` says whether alerts reach alert-hub (`sds.instance.alert_book`), `runner` gives
    what's known of the runner, and `heartbeat` whether the heartbeat's address is placed."""
    routes = live_routes(build, names_the_commit=True)

    @routes.get("/ready")
    def ready() -> JSONResponse:
        look = runner()
        result = readiness(engine, look)
        status, said = STATUSES[result.answer]
        about = {
            "runner": look.runner.value,
            "lanes": {name: state.value for name, state in look.lanes.items()},
            "stop": NOT_READ if look.stop is None else look.stop.value,
            "alerts": look.alerts.answer.value,
            "heartbeat": heartbeat().value,
        }
        if result.answer is Answer.PASSED:
            return JSONResponse({"status": said, **about}, status_code=status)
        LOG.warning("the instance isn't ready", answer=said, reason=result.reason)
        return JSONResponse({"status": said, "reason": result.reason, **about}, status_code=status)

    @routes.get("/alerts")
    async def alerts_arrive() -> JSONResponse:
        result = alerts()
        said = ALERTS_SAID[result.answer]
        if result.answer is Answer.PASSED:
            return JSONResponse({"status": said})
        return JSONResponse({"status": said, "reason": result.reason}, status_code=503)

    return routes


def readiness(engine: Engine, look: Look) -> Result:
    """The runner's part and the record's, with the reason of each that isn't passed. A failed
    runner is the answer alone."""
    if look.ready.answer is Answer.FAILED:
        return look.ready
    each = (run_check(READY_CHECK, lambda: _ready(engine)), look.ready)
    reason = "; ".join(one.reason for one in each if one.reason)
    return Result(READY, combine(READY, each).answer, reason)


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
