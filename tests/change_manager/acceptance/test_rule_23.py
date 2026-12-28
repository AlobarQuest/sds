"""Rule 23 for the acceptance route: whatever the instance answers, and wherever the route stops,
no page, header, or log line holds the person's login token, and no header or log line the posted
reason, which only a page's body gives back, escaped. The capture sees the caller's line, so a log
line that held either would be seen."""

import time
from urllib.parse import urlencode

import pytest

from sds.change_manager.acceptance_form import ACCEPTANCE
from sds.change_manager.answer_form import REASON
from sds.change_manager.sign_in_parts import WORKS_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE
from sds.instance.web import wire
from sds.intake.answers import Refusal, Taken
from tests.change_manager.acceptance.conftest import AT_THE_GATE
from tests.change_manager.conftest import WORK, AnswersAfterReading
from tests.change_manager.test_answer_route import OWN

MARKER = "made-up-reason-<marker>-1"
PATH = f"{WORKS_PATH}/{WORK}/rounds/1/acceptance"

CASES = {
    "stored": ((200, {wire.TAKEN: Taken.STORED.value}), None, PATH),
    "refused": (
        (400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.A_SECRET.name}),
        None,
        PATH,
    ),
    "a refused login": (
        (400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.LOGIN_REFUSED.name}),
        None,
        PATH,
    ),
    "couldn't check": ((503, {wire.TAKEN: Taken.COULDNT_CHECK.value}), None, PATH),
    "the read again couldn't check": (None, (500, b"not json"), PATH),
    "the work moved on": (None, None, f"{WORKS_PATH}/{WORK}/rounds/2/acceptance"),
}


@pytest.fixture
def instance(read_body):
    read_body[wire.WORKS][0][wire.PLACE] = dict(AT_THE_GATE)
    made_up = AnswersAfterReading()
    made_up.replies(200, read_body)
    return made_up


@pytest.mark.parametrize(("answered", "read", "path"), CASES.values(), ids=CASES.keys())
def test_rule_23_no_page_or_log_line_holds_the_token_and_no_log_line_the_reason(
    change_manager, instance, sessions, token, capsys, caplog, answered, read, path
):
    caplog.set_level("INFO")
    if answered is not None:
        instance.answers(*answered)
    if read is not None:
        instance.replies(*read)
    session = sessions.begin(token, int(time.time()) + 600)
    response = change_manager.post(
        path,
        content=urlencode({ACCEPTANCE: wire.NOT_ACCEPT, REASON: MARKER}).encode(),
        headers={**OWN, "Cookie": f"{SESSION_COOKIE}={session}"},
    )
    captured = capsys.readouterr()
    logged = "\n".join([captured.out, captured.err, caplog.text])
    assert "change manager call" in logged
    for everything in (str(response.headers), logged):
        assert "made-up-reason" not in everything
        assert "marker" not in everything
    assert MARKER not in response.text
    assert token.reveal() not in response.text + str(response.headers) + logged
