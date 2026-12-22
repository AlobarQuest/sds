"""What every SDS web application shares: FastAPI's telemetry off, and the live route.

It imports FastAPI and the commit's field alone, so an application that has no record, such as
Change Manager, can mount the live route without loading the record or the instance's paths.

`/health/live` answers 200 with the build, or `None` when the build is unknown. The key is always
there, and nothing guesses it. It touches no database, and is answered on the event loop, with no
worker thread, so it answers while every one is busy. Its path is Infra Brain 217's. An
application that reports its running commit at this address, as the instance does, gives the build
again in `COMMIT_FIELD`, the field the running-commit module reads; Change Manager reports its
commit at `/version` instead, so its live reply leaves the field out.
"""

from typing import Final

from fastapi import APIRouter
from fastapi.telemetry import TelemetryConfig

from sds.instance.build_commit import COMMIT_FIELD

TELEMETRY_OFF: Final[TelemetryConfig] = {
    "tracing": False,
    "metrics": False,
    "logs": False,
    "auto_configure": False,
}


def live_routes(build: str | None, *, names_the_commit: bool = False) -> APIRouter:
    """The `/health` routes with `/health/live` on them, for `build`, or None when it's unknown.
    With `names_the_commit`, the reply gives the build in `COMMIT_FIELD` too."""
    if build is not None and (not isinstance(build, str) or not build.strip()):
        raise ValueError("a build is a name, or None when it's unknown")
    routes = APIRouter(prefix="/health")

    @routes.get("/live")
    async def live() -> dict[str, str | None]:
        reply = {"status": "live", "build": build}
        return reply | {COMMIT_FIELD: build} if names_the_commit else reply

    return routes
