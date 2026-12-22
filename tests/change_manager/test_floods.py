"""A flood of sign-ins or of credential checks shuts nobody out of Change Manager: a sign-in begun
after 2,000 others finishes, the live route answers while every worker thread is busy, and the
credential check runs once at a time and gives its kept answer in between."""

import asyncio
import threading
from urllib.parse import parse_qs, urlsplit

import anyio.to_thread
import httpx
import pytest
from fastapi import FastAPI

from sds.change_manager.credential_check import (
    ANSWER_FIELD,
    FRESH,
    KEPT_SECONDS,
    credential_check_route,
)
from sds.change_manager.sign_in_parts import (
    CREDENTIAL_CHECK_PATH,
    HOME_PATH,
    LIVE_PATH,
    SIGN_IN_PATH,
)
from sds.change_manager.sign_in_routes import SESSION_COOKIE, STATE_COOKIE
from sds.checks.result import Answer
from sds.instance.web.every_application import live_routes
from tests.change_manager.conftest import CALLBACK_PATH, Clock

FLOOD = 2_000
# How long a test waits for what should happen at once, before it fails.
SOON = 5.0


def test_a_sign_in_after_two_thousand_begun_ones_succeeds(
    change_manager, made_up_login_service, login_service, sessions
):
    for _ in range(FLOOD):
        assert change_manager.get(SIGN_IN_PATH).status_code == 303
    change_manager.cookies.clear()
    start = change_manager.get(SIGN_IN_PATH)
    assert start.status_code == 303
    query = parse_qs(urlsplit(start.headers["location"]).query)
    claims = login_service.claims(nonce=query["nonce"][0])
    made_up_login_service.gives_token(login_service.token(claims))
    cookie = start.cookies[STATE_COOKIE]
    change_manager.cookies.clear()
    back = change_manager.get(
        CALLBACK_PATH,
        params={"state": query["state"][0], "code": "made-up-code-1"},
        headers={"Cookie": f"{STATE_COOKIE}={cookie}"},
    )
    assert (back.status_code, back.headers["location"]) == (303, HOME_PATH)
    assert SESSION_COOKIE in back.cookies
    assert len(sessions) == 1


class HeldCheck:
    """A credential check that waits, once `holds` is set, until it's let go. It counts its runs,
    and the most that ran at once."""

    def __init__(self):
        self.answer = Answer.PASSED
        self.runs = 0
        self.most_at_once = 0
        self.holds = False
        self.raises = False
        self.let_go = threading.Event()
        self._now = 0
        self._lock = threading.Lock()

    def check_credential(self):
        with self._lock:
            self.runs += 1
            self._now += 1
            self.most_at_once = max(self.most_at_once, self._now)
        if self.raises:
            raise ValueError("made-up")
        answer = self.answer
        if self.holds:
            assert self.let_go.wait(4 * SOON)
        with self._lock:
            self._now -= 1
        return answer


@pytest.fixture
def held():
    return HeldCheck()


@pytest.fixture
def asking(held, clock: Clock):
    """An application with the live route and the credential check's, as a client on one loop."""
    application = FastAPI()
    application.include_router(live_routes("made-up-build"))
    application.include_router(credential_check_route(held, clock))
    transport = httpx.ASGITransport(app=application)
    return lambda: httpx.AsyncClient(transport=transport, base_url="https://made-up.example.test")


async def until(true):
    async with asyncio.timeout(SOON):
        while not true():
            await asyncio.sleep(0.001)


def test_live_answers_while_every_worker_thread_is_busy(asking):
    async def flooded():
        let_go = threading.Event()
        limiter = anyio.to_thread.current_default_thread_limiter()
        threads = int(limiter.total_tokens)
        busy = [asyncio.create_task(anyio.to_thread.run_sync(let_go.wait)) for _ in range(threads)]
        try:
            await until(lambda: limiter.available_tokens == 0)
            async with asking() as client, asyncio.timeout(SOON):
                return await client.get(LIVE_PATH)
        finally:
            let_go.set()
            await asyncio.gather(*busy)

    assert asyncio.run(flooded()).status_code == 200


def test_a_burst_of_credential_checks_runs_one_and_holds_one_thread(asking, held):
    async def burst():
        held.holds = True
        async with asking() as client:
            asks = [asyncio.create_task(client.get(CREDENTIAL_CHECK_PATH)) for _ in range(100)]
            try:
                await until(lambda: held.runs)
                # The live route answers behind the burst, and no more threads are taken.
                assert (await client.get(LIVE_PATH)).status_code == 200
                used = anyio.to_thread.current_default_thread_limiter().borrowed_tokens
            finally:
                held.let_go.set()
            return used, await asyncio.gather(*asks)

    used, replies = asyncio.run(burst())
    assert used == 1
    assert (held.runs, held.most_at_once) == (1, 1)
    assert {reply.json()[ANSWER_FIELD] for reply in replies} == {Answer.PASSED.value}


@pytest.mark.parametrize("kept", list(Answer))
def test_the_answer_is_kept_for_its_time_and_then_checked_again(asking, held, clock, kept):
    async def answers():
        given = []
        async with asking() as client:
            steps = ((0, kept), (KEPT_SECONDS - 0.5, Answer.FAILED), (0.5, Answer.FAILED))
            for later, now in steps:
                clock.now += later
                held.answer = now
                reply = await client.get(CREDENTIAL_CHECK_PATH)
                given.append(reply.json()[ANSWER_FIELD])
        return given

    assert asyncio.run(answers()) == [kept.value, kept.value, Answer.FAILED.value]
    assert held.runs == 2


def test_an_ask_for_a_fresh_answer_never_gets_a_check_begun_before_it(asking, held, clock):
    async def switched():
        held.holds = True
        async with asking() as client:
            before = asyncio.create_task(client.get(CREDENTIAL_CHECK_PATH))
            await until(lambda: held.runs)
            clock.now += 0.5
            held.answer = Answer.FAILED
            after = [
                asyncio.create_task(client.get(CREDENTIAL_CHECK_PATH, headers=FRESH))
                for _ in range(20)
            ]
            await asyncio.sleep(0.05)
            clock.now += 0.5
            held.let_go.set()
            return await before, await asyncio.gather(*after)

    before, after = asyncio.run(switched())
    assert before.json()[ANSWER_FIELD] == Answer.PASSED.value
    assert {reply.json()[ANSWER_FIELD] for reply in after} == {Answer.FAILED.value}
    # The twenty shared the one check begun after them.
    assert (held.runs, held.most_at_once) == (2, 1)


@pytest.mark.parametrize("given", ["No-Cache", "max-age=0, no-cache"])
def test_a_fresh_answer_is_asked_for_by_the_directive_however_its_spelled(asking, held, given):
    async def asked():
        async with asking() as client:
            await client.get(CREDENTIAL_CHECK_PATH)
            await client.get(CREDENTIAL_CHECK_PATH, headers={"Cache-Control": given})

    asyncio.run(asked())
    assert held.runs == 2


def test_a_check_that_raises_keeps_nothing_and_the_next_ask_checks_again(asking, held):
    async def raised():
        held.raises = True
        async with asking() as client:
            with pytest.raises(ValueError, match="made-up"):
                await client.get(CREDENTIAL_CHECK_PATH)
            held.raises = False
            return await client.get(CREDENTIAL_CHECK_PATH)

    assert asyncio.run(raised()).json() == {ANSWER_FIELD: Answer.PASSED.value}
