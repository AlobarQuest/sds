"""What every SDS web application shares: FastAPI's telemetry off, and the live route.

It imports FastAPI alone, so an application that has no record, such as Change Manager, can mount
the live route without loading the record or the instance's paths.

`/health/live` answers 200 with the build, or `None` when the build is unknown. The key is always
there, and nothing guesses it. It touches no database. Its path is Infra Brain 217's.
"""

from typing import Final

from fastapi import APIRouter
from fastapi.telemetry import TelemetryConfig

TELEMETRY_OFF: Final[TelemetryConfig] = {
    "tracing": False,
    "metrics": False,
    "logs": False,
    "auto_configure": False,
}


def live_routes(build: str | None) -> APIRouter:
    """The `/health` routes with `/health/live` on them, for `build`, or None when it's unknown."""
    if build is not None and (not isinstance(build, str) or not build.strip()):
        raise ValueError("a build is a name, or None when it's unknown")
    routes = APIRouter(prefix="/health")

    @routes.get("/live")
    def live() -> dict[str, str | None]:
        return {"status": "live", "build": build}

    return routes
