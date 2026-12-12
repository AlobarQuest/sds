"""The landlord's run and close asks as calls: each ask and reply both ways, for each answer, and a
couldn't check in fixed words for each reply of another shape."""

import json
import secrets
from dataclasses import replace

import pytest

from sds.identity_and_secrets.landlord_launch_run import (
    Close,
    CloseAnswer,
    Run,
    RunAnswer,
)
from sds.identity_and_secrets.launch_run_call import (
    COULDNT_CLOSE,
    COULDNT_RUN,
    REASONS,
    close_ask,
    close_asked,
    close_reply,
    read_close_reply,
    read_run_reply,
    run_ask,
    run_asked,
    run_reply,
)
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH, MARKER, OTHER_LAUNCH
from tests.identity_and_secrets.landlord.launch_run.conftest import (
    CLOSE_ANSWERS,
    RUN,
    RUN_ANSWERS,
    RUN_ASKED,
    STEP,
    malformed_close,
    malformed_run,
)

MALFORMED_RUN = malformed_run(MARKER)
MALFORMED_CLOSE = malformed_close(MARKER)
NOT_NAMES = ["", LAUNCH.upper(), f"{LAUNCH} ", "-launch", None, 7]
RUN_NAMES = {"launch": LAUNCH, "step": STEP}


def test_the_run_ask_comes_back_as_the_run_it_names():
    made = replace(
        RUN_ASKED,
        launch=f"launch-{secrets.token_hex(4)}",
        step=secrets.randbelow(50) + 1,
        command=("sh", f"ünïcode {secrets.token_hex(4)} 🙂", '--flag="quoted"'),
    )
    assert run_asked(run_ask(made)) == made


def test_the_run_ask_holds_exactly_the_four_values():
    assert json.loads(run_ask(RUN_ASKED)) == RUN


@pytest.mark.parametrize("launch", NOT_NAMES)
def test_a_run_ask_names_only_a_landlord_name(launch):
    with pytest.raises(ValueError):
        run_ask(replace(RUN_ASKED, launch=launch))


@pytest.mark.parametrize("asked", [None, RUN, json.dumps(RUN)])
def test_a_run_ask_is_made_only_from_a_run_ask(asked):
    with pytest.raises(ValueError):
        run_ask(asked)


def _asking(**changed: object) -> str:
    return json.dumps(RUN | changed)


@pytest.mark.parametrize(
    "text",
    [
        None,
        run_ask(RUN_ASKED).encode(),
        "",
        f"not json {MARKER}",
        json.dumps([MARKER]),
        json.dumps({key: value for key, value in RUN.items() if key != "step"}),
        _asking(detail=MARKER),
        _asking(launch=[MARKER]),
        _asking(launch=f"{MARKER} !"),
        _asking(step=0),
        _asking(step=True),
        _asking(step=1.0),
        _asking(command=MARKER),
        _asking(command=[]),
        _asking(command=[MARKER, 7]),
        _asking(command=["", MARKER]),
        _asking(time_limit_s=0),
        _asking(time_limit_s=10**9),
        run_ask(RUN_ASKED)[:-1] + f',"launch":"{MARKER}"}}',
    ],
)
def test_a_run_ask_of_another_shape_is_refused_without_repeating_it(text):
    with pytest.raises(ValueError) as refused:
        run_asked(text)
    assert MARKER not in str(refused.value)


@pytest.mark.parametrize("answer", RUN_ANSWERS.values(), ids=RUN_ANSWERS.keys())
def test_each_run_answer_comes_back_as_it_was(answer):
    read = read_run_reply(run_reply(RUN_ASKED, answer), RUN_ASKED)
    if answer.answer is Run.COULDNT_CHECK:
        assert read == RunAnswer(Run.COULDNT_CHECK, reason=COULDNT_RUN)
    else:
        assert read == answer


@pytest.mark.parametrize("answer", RUN_ANSWERS.values(), ids=RUN_ANSWERS.keys())
def test_a_run_reply_holds_the_run_asked_the_answer_and_what_its_kind_gives(answer):
    given: dict[str, object] = {}
    if answer.answer is Run.FINISHED:
        assert answer.network is not None
        given = {
            "exit_code": answer.exit_code,
            "output": answer.output,
            "output_cut": answer.output_cut,
            "network": answer.network.value,
        }
    if answer.refusal is not None:
        given = {"refused": answer.refusal.value}
    written = json.loads(run_reply(RUN_ASKED, answer))
    assert written == RUN_NAMES | {"answer": answer.answer.value} | given


def test_a_timed_out_run_is_written_with_no_exit_code():
    written = json.loads(run_reply(RUN_ASKED, RUN_ANSWERS["finished, timed out"]))
    assert written["exit_code"] is None


def test_the_same_answer_gives_the_same_text():
    one = RunAnswer(Run.COULDNT_CHECK, reason="one reason")
    other = RunAnswer(Run.COULDNT_CHECK, reason="another reason")
    assert run_reply(RUN_ASKED, one) == run_reply(RUN_ASKED, other)
    one, other = (CloseAnswer(Close.COULDNT_CHECK, reason=each) for each in ("one", "other"))
    assert close_reply(LAUNCH, one) == close_reply(LAUNCH, other)


@pytest.mark.parametrize("answer", [None, "finished", Run.FINISHED, CloseAnswer(Close.CLOSED), RUN])
def test_a_run_reply_holds_only_a_runs_answer(answer):
    with pytest.raises(ValueError):
        run_reply(RUN_ASKED, answer)


@pytest.mark.parametrize("asked", [None, RUN, LAUNCH])
def test_a_run_reply_and_its_read_are_about_a_run_ask(asked):
    with pytest.raises(ValueError):
        run_reply(asked, RUN_ANSWERS["gone"])
    with pytest.raises(ValueError):
        read_run_reply(run_reply(RUN_ASKED, RUN_ANSWERS["gone"]), asked)


@pytest.mark.parametrize("text", MALFORMED_RUN.values(), ids=MALFORMED_RUN.keys())
def test_a_run_reply_of_another_shape_couldnt_check_in_fixed_words(text):
    read = read_run_reply(text, RUN_ASKED)
    assert read.answer is Run.COULDNT_CHECK
    assert read.reason in REASONS
    assert MARKER not in read.reason


@pytest.mark.parametrize("answer", RUN_ANSWERS.values(), ids=RUN_ANSWERS.keys())
@pytest.mark.parametrize("changed", [{"launch": OTHER_LAUNCH}, {"step": STEP + 1}])
def test_a_run_reply_about_another_launch_or_step_couldnt_check(answer, changed):
    read = read_run_reply(run_reply(replace(RUN_ASKED, **changed), answer), RUN_ASKED)
    assert read.answer is Run.COULDNT_CHECK
    assert read.reason in REASONS


def test_the_close_ask_comes_back_as_the_launch_it_names():
    launch = f"launch-{secrets.token_hex(4)}"
    assert json.loads(close_ask(launch)) == {"launch": launch}
    assert close_asked(close_ask(launch)) == launch


@pytest.mark.parametrize("launch", NOT_NAMES)
def test_a_close_ask_names_only_a_landlord_name(launch):
    with pytest.raises(ValueError):
        close_ask(launch)


@pytest.mark.parametrize(
    "text",
    [
        None,
        close_ask(LAUNCH).encode(),
        "",
        f"not json {MARKER}",
        json.dumps([MARKER]),
        json.dumps({}),
        json.dumps({"launch": LAUNCH, "detail": MARKER}),
        json.dumps({"launch": f"{MARKER} !"}),
        json.dumps({"launch": [MARKER]}),
        close_ask(LAUNCH)[:-1] + f',"launch":"{MARKER}"}}',
    ],
)
def test_a_close_ask_of_another_shape_is_refused_without_repeating_it(text):
    with pytest.raises(ValueError) as refused:
        close_asked(text)
    assert MARKER not in str(refused.value)


@pytest.mark.parametrize("answer", CLOSE_ANSWERS.values(), ids=CLOSE_ANSWERS.keys())
def test_each_close_answer_comes_back_as_it_was(answer):
    read = read_close_reply(close_reply(LAUNCH, answer), LAUNCH)
    if answer.answer is Close.COULDNT_CHECK:
        assert read == CloseAnswer(Close.COULDNT_CHECK, reason=COULDNT_CLOSE)
    else:
        assert read == answer


@pytest.mark.parametrize("answer", CLOSE_ANSWERS.values(), ids=CLOSE_ANSWERS.keys())
def test_a_close_reply_holds_the_launch_the_answer_and_a_refusals_value(answer):
    refused = {} if answer.refusal is None else {"refused": answer.refusal.value}
    assert (
        json.loads(close_reply(LAUNCH, answer))
        == {"launch": LAUNCH, "answer": answer.answer.value} | refused
    )


@pytest.mark.parametrize("answer", [None, "closed", Close.CLOSED, RUN_ANSWERS["gone"]])
def test_a_close_reply_holds_only_a_closes_answer(answer):
    with pytest.raises(ValueError):
        close_reply(LAUNCH, answer)


@pytest.mark.parametrize("launch", NOT_NAMES)
def test_a_close_reply_and_its_read_name_only_a_landlord_name(launch):
    with pytest.raises(ValueError):
        close_reply(launch, CLOSE_ANSWERS["couldn't check"])
    with pytest.raises(ValueError):
        read_close_reply(close_reply(LAUNCH, CLOSE_ANSWERS["closed"]), launch)


@pytest.mark.parametrize("text", MALFORMED_CLOSE.values(), ids=MALFORMED_CLOSE.keys())
def test_a_close_reply_of_another_shape_couldnt_check_in_fixed_words(text):
    read = read_close_reply(text, LAUNCH)
    assert read.answer is Close.COULDNT_CHECK
    assert read.reason in REASONS
    assert MARKER not in read.reason


@pytest.mark.parametrize("answer", CLOSE_ANSWERS.values(), ids=CLOSE_ANSWERS.keys())
def test_a_close_reply_about_another_launch_couldnt_check(answer):
    read = read_close_reply(close_reply(OTHER_LAUNCH, answer), LAUNCH)
    assert read.answer is Close.COULDNT_CHECK
    assert read.reason in REASONS


@pytest.mark.parametrize("answer", RUN_ANSWERS.values(), ids=RUN_ANSWERS.keys())
def test_a_run_reply_never_echoes_the_command(answer):
    asked = replace(RUN_ASKED, command=("make", MARKER))
    assert MARKER not in run_reply(asked, answer)


def test_a_finished_runs_reply_holds_its_output():
    written = json.loads(run_reply(RUN_ASKED, RUN_ANSWERS["finished"]))
    assert written["output"] == RUN_ANSWERS["finished"].output
