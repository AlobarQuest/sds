"""Rule 23, the Warden's view's part: the Warden's login token, the session's id, and Change
Manager's credential reach no page, header, or log line, whatever the instance answers. The caller's
line for the read is the positive control, so the absences mean something."""

import logging

import pytest

from sds.change_manager.sign_in_parts import WARDENS_PATH
from sds.instance.web import wire
from sds.intake.answers import Refusal, Taken
from tests.change_manager.wardens_view.conftest import as_the_warden, got


@pytest.mark.parametrize(
    "reply",
    [
        (200, None),
        (400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.LOGIN_REFUSED.name}),
        (503, {wire.TAKEN: Taken.COULDNT_CHECK.value}),
    ],
    ids=["read", "login refused", "couldn't check"],
)
def test_rule_23_no_page_or_log_holds_the_wardens_token_session_id_or_credential(
    change_manager,
    instance,
    read_body,
    wardens_session,
    wardens_token,
    credential_text,
    capsys,
    caplog,
    reply,
):
    caplog.set_level(logging.INFO)
    caplog.set_level(logging.WARNING, logger="httpx")
    status, body = reply
    instance.replies(status, read_body if body is None else body)
    response = got(change_manager, WARDENS_PATH, **as_the_warden(wardens_session))
    captured = capsys.readouterr()
    logged = "\n".join([captured.out, captured.err, caplog.text])
    assert "change manager call" in logged
    written = "\n".join([response.text, str(response.headers), logged])
    for held in (wardens_token.reveal(), wardens_session, credential_text):
        assert held not in written
