"""Change Manager's credential check path: `GET` `CREDENTIAL_CHECK_PATH`, for a rotation (rule 16)
and for the instance's lane that puts a credential back (`sds.instance.credential_lane`).

A check is the caller's one check (`Caller.check_credential`): a read of the instance's record with
Change Manager's credential as it's placed at that moment and no login. The reply is 200 with one
field, `answer`, holding passed, failed, or couldn't check as `Answer` spells them, and no cache may
keep it. A credential that isn't placed is failed. No secret goes in or out (rule 23): it gives no
credential, token, or fingerprint. It needs no sign-in, and opens nothing else.

One check runs at a time, on one worker thread, and its answer is kept for `KEPT_SECONDS` from when
the check began. Every other ask waits its turn on the event loop, holding no thread, so a burst of
asks takes no thread from Change Manager's pages, however slow the instance is.

An ask with `Cache-Control: no-cache` (RFC 9111 section 5.2.1.4) gets only a check begun after it. A
rotation asks this way once it has placed a new value, and judges the reply itself, so an answer
from before the switch never passes it; the lane asks this way every time. Those asks wait their
turn too, and share the next check, so they never run two at once.
"""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final, Protocol

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from sds.change_manager.sign_in_parts import CREDENTIAL_CHECK_PATH
from sds.checks.result import Answer

ANSWER_FIELD: Final = "answer"
# How long an answer is kept, from when its check began.
KEPT_SECONDS: Final = 5.0
# The request header that asks for a check begun after the ask.
FRESH: Final = {"Cache-Control": "no-cache"}


class ChecksTheCredential(Protocol):
    def check_credential(self) -> Answer: ...


@dataclass(frozen=True)
class _Kept:
    answer: Answer
    began: float


class _OneAtATime:
    """The caller's check, one run at a time, and the last run's answer."""

    def __init__(self, caller: ChecksTheCredential, clock: Callable[[], float]) -> None:
        self._caller = caller
        self._clock = clock
        self._turn = asyncio.Lock()
        self._kept: _Kept | None = None

    async def answer(self, oldest: float) -> Answer:
        """The answer of a check begun less than `oldest` seconds before this ask, or after it."""
        begun_after = self._clock() - oldest
        async with self._turn:
            kept = self._kept
            if kept is None or kept.began <= begun_after:
                began = self._clock()
                kept = _Kept(await run_in_threadpool(self._caller.check_credential), began)
                self._kept = kept
            return kept.answer


def credential_check_route(
    caller: ChecksTheCredential, clock: Callable[[], float] = time.monotonic
) -> APIRouter:
    """The path, answering with `caller`'s check, its answer's age by `clock`, a count of seconds
    that never goes back."""
    routes = APIRouter()
    checks = _OneAtATime(caller, clock)

    @routes.get(CREDENTIAL_CHECK_PATH)
    async def credential_check(request: Request) -> JSONResponse:
        answer = await checks.answer(0.0 if _asks_fresh(request) else KEPT_SECONDS)
        return JSONResponse({ANSWER_FIELD: answer.value}, headers={"Cache-Control": "no-store"})

    return routes


def _asks_fresh(request: Request) -> bool:
    """Whether the request's `Cache-Control`, a list of directives in any case, holds `FRESH`'s."""
    [(name, fresh)] = FRESH.items()
    directives = ",".join(request.headers.getlist(name)).split(",")
    return fresh in {each.strip().lower() for each in directives}
