"""Rule 23, the run and close asks' part: the landlord credential goes only where it's used.

The credential goes only into the Authorization header, never the URL or the body. A run whose
launch name or any command argument holds it, a close or a remove whose launch name holds it, is
never sent. It never shows in an answer, a reason, a reply's text, or a `repr`, including when the
landlord echoes it back in a command's output. The run call never puts a couldn't check's reason in
its reply, and no reply's text reaches the reason its read gives.
"""

from dataclasses import replace

import pytest

from sds.identity_and_secrets.landlord_launch import ENDED_STATUS, Remove
from sds.identity_and_secrets.landlord_launch_run import (
    CLOSED_STATUS,
    FINISHED_STATUS,
    RUNNING_STATUS,
    Close,
    CloseAnswer,
    Run,
    RunAnswer,
)
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    CredentialAnswer,
)
from sds.identity_and_secrets.launch_run_call import (
    COULDNT_CLOSE,
    COULDNT_RUN,
    close_reply,
    read_close_reply,
    read_run_reply,
    run_reply,
)
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, reply
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH
from tests.identity_and_secrets.landlord.launch_run.conftest import (
    RUN_ASKED,
    STEP,
    finished_body,
    malformed_close,
    malformed_run,
)

RUN_ECHOES = [
    (FINISHED_STATUS, finished_body(output=CREDENTIAL)),
    (FINISHED_STATUS, finished_body(output=f"line one\nBearer {CREDENTIAL}\nline three")),
    (FINISHED_STATUS, finished_body(output=CREDENTIAL, output_cut=True, exit_code=None)),
    (FINISHED_STATUS, finished_body(launch=CREDENTIAL)),
    (FINISHED_STATUS, finished_body(command=[CREDENTIAL])),
    (FINISHED_STATUS, finished_body(network=CREDENTIAL)),
    (FINISHED_STATUS, finished_body(detail=CREDENTIAL)),
    (FINISHED_STATUS, CREDENTIAL.encode()),
    (RUNNING_STATUS, {"launch": CREDENTIAL, "step": STEP}),
    (ENDED_STATUS, {"launch": CREDENTIAL}),
    (REFUSED_STATUS, {REFUSED_KEY: CREDENTIAL}),
    (401, {"error": f"unknown credential {CREDENTIAL}"}),
    (500, f"Traceback: {CREDENTIAL}".encode()),
]
CLOSE_ECHOES = [
    (CLOSED_STATUS, {"launch": CREDENTIAL}),
    (CLOSED_STATUS, {"launch": LAUNCH, "detail": CREDENTIAL}),
    (ENDED_STATUS, {"launch": CREDENTIAL}),
    (REFUSED_STATUS, {REFUSED_KEY: CREDENTIAL}),
    (500, f"Traceback: {CREDENTIAL}".encode()),
]


def _shows_none(*texts: str, credential: str = CREDENTIAL) -> None:
    for text in texts:
        assert credential not in text


def _only_in_its_header(sent) -> None:
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"
    others = [value for name, value in sent.headers.items() if name != "Authorization"]
    assert all(CREDENTIAL not in text for text in (sent.url, *others))
    assert CREDENTIAL.encode() not in (sent.body or b"")


@pytest.mark.usefixtures("launched")
def test_rule_23_the_credential_goes_only_in_the_authorization_header(run, close, landlord):
    run()
    close()
    for sent in landlord.sent:
        _only_in_its_header(sent)


@pytest.mark.usefixtures("launched")
def test_rule_23_answers_and_the_callers_repr_show_no_credential(caller, run, close):
    for answer in (run(), run(), close(), close()):
        _shows_none(repr(answer), str(answer))
    _shows_none(repr(caller), str(caller))


@pytest.mark.parametrize(("status", "body"), RUN_ECHOES)
def test_rule_23_a_run_reply_that_echoes_the_credential_shows_none_of_it(
    run, landlord, status, body
):
    landlord.answer(reply(status, body))
    answer = run()
    assert answer.answer is Run.COULDNT_CHECK
    assert answer.output is None
    _shows_none(repr(answer), answer.reason)


@pytest.mark.parametrize(("status", "body"), CLOSE_ECHOES)
def test_rule_23_a_close_reply_that_echoes_the_credential_shows_none_of_it(
    close, landlord, status, body
):
    landlord.answer(reply(status, body))
    answer = close()
    assert answer.answer is Close.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)


@pytest.mark.usefixtures("launched")
def test_rule_23_a_command_whose_output_holds_the_credential_couldnt_check(run, landlord):
    landlord.output = f"printenv gave {CREDENTIAL}"
    answer = run()
    assert answer.answer is Run.COULDNT_CHECK
    assert "output holds the landlord credential" in answer.reason
    _shows_none(repr(answer), answer.reason)


def test_rule_23_a_credential_source_whose_reason_holds_it_shows_none_of_it(
    run, close, placed, landlord
):
    placed.answer = CredentialAnswer(Read.COULDNT_CHECK, reason=f"bad file: {CREDENTIAL}")
    for answer in (run(), close()):
        assert answer.answer in (Run.COULDNT_CHECK, Close.COULDNT_CHECK)
        _shows_none(repr(answer), answer.reason)
    assert landlord.sent == []


def test_rule_23_a_credential_source_that_raises_with_it_shows_none_of_it(run, close, placed):
    placed.raises = OSError(f"could not open {CREDENTIAL}")
    _shows_none(run().reason, close().reason)


def test_rule_23_a_sender_that_raises_with_it_shows_none_of_it(run, close, landlord):
    landlord.raises = ConnectionError(f"reset while sending Bearer {CREDENTIAL}")
    for answer in (run(), close()):
        _shows_none(repr(answer), answer.reason)


def _placed_as(placed, landlord, credential: str) -> None:
    placed.answer = CredentialAnswer(Read.THE_VALUE, SecretValue(credential))
    landlord.credential = credential


@pytest.mark.parametrize("mark", ["", '"', "\\"])
@pytest.mark.parametrize("where", [0, 1, -1])
def test_rule_23_a_command_argument_holding_the_credential_is_never_sent(
    run, landlord, placed, mark, where
):
    credential = f"{CREDENTIAL}{mark}tail"
    _placed_as(placed, landlord, credential)
    command = ["make", "test", "--verbose"]
    command[where] = f"--token={credential}"
    answer = run(command=command)
    assert answer.answer is Run.COULDNT_CHECK
    assert "holds the landlord credential" in answer.reason
    _shows_none(repr(answer), answer.reason, credential=credential)
    assert landlord.sent == []


def test_rule_23_a_run_whose_launch_name_is_the_credential_is_never_sent(run, landlord, placed):
    # A credential of a launch name's shape, made when the test runs.
    credential = "-".join(("landlord", "made", "up", "x9"))
    _placed_as(placed, landlord, credential)
    answer = run(launch=credential)
    assert answer.answer is Run.COULDNT_CHECK
    assert "holds the landlord credential" in answer.reason
    _shows_none(repr(answer), answer.reason, credential=credential)
    assert landlord.sent == []


def test_rule_23_a_close_whose_launch_name_is_the_credential_is_never_sent(close, landlord, placed):
    credential = "-".join(("landlord", "made", "up", "x9"))
    _placed_as(placed, landlord, credential)
    answer = close(credential)
    assert answer.answer is Close.COULDNT_CHECK
    assert "holds the landlord credential" in answer.reason
    _shows_none(repr(answer), answer.reason, credential=credential)
    assert landlord.sent == []


def test_rule_23_a_remove_whose_launch_name_holds_the_credential_is_never_sent(
    caller, landlord, placed
):
    credential = "-".join(("landlord", "made", "up", "x9"))
    _placed_as(placed, landlord, credential)
    answer = caller.remove_launch(f"launch-{credential}")
    assert answer.answer is Remove.COULDNT_CHECK
    assert "holds the landlord credential" in answer.reason
    _shows_none(repr(answer), answer.reason, credential=credential)
    assert landlord.sent == []


def test_rule_23_the_reply_to_a_run_refused_for_holding_the_credential_doesnt_hold_it(
    run, landlord
):
    command = ["make", f"--token={CREDENTIAL}"]
    answer = run(command=command)
    assert answer.answer is Run.COULDNT_CHECK
    assert landlord.sent == []
    _shows_none(run_reply(replace(RUN_ASKED, command=tuple(command)), answer))


def test_rule_23_the_calls_replies_never_hold_a_couldnt_check_reason():
    said = f"the landlord said {CREDENTIAL}"
    text = run_reply(RUN_ASKED, RunAnswer(Run.COULDNT_CHECK, reason=said))
    _shows_none(text)
    assert read_run_reply(text, RUN_ASKED).reason == COULDNT_RUN
    text = close_reply(LAUNCH, CloseAnswer(Close.COULDNT_CHECK, reason=said))
    _shows_none(text)
    assert read_close_reply(text, LAUNCH).reason == COULDNT_CLOSE


RUN_ECHOED = malformed_run(CREDENTIAL)
CLOSE_ECHOED = malformed_close(CREDENTIAL)


@pytest.mark.parametrize("text", RUN_ECHOED.values(), ids=RUN_ECHOED.keys())
def test_rule_23_no_run_reply_text_reaches_the_reason_its_read_gives(text):
    answer = read_run_reply(text, RUN_ASKED)
    assert answer.answer is Run.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)


@pytest.mark.parametrize("text", CLOSE_ECHOED.values(), ids=CLOSE_ECHOED.keys())
def test_rule_23_no_close_reply_text_reaches_the_reason_its_read_gives(text):
    answer = read_close_reply(text, LAUNCH)
    assert answer.answer is Close.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)
