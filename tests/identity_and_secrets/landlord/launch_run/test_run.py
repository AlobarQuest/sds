"""The landlord caller's ask to run one command in a launch: finished, running, gone, refused, or
couldn't check."""

from typing import Any

import pytest

from sds.identity_and_secrets.landlord_launch import ENDED_STATUS, LONGEST_TIME_LIMIT_S
from sds.identity_and_secrets.landlord_launch_run import (
    FINISHED_STATUS,
    LONGEST_ARGUMENT,
    MOST_ARGUMENTS,
    MOST_OUTPUT_BYTES,
    RUN_PATH,
    RUNNING_STATUS,
    Network,
    Run,
    RunAnswer,
)
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    Refusal,
)
from sds.identity_and_secrets.placed_file import CredentialAnswer
from sds.identity_and_secrets.store import Read
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, HOST, reply
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH, OTHER_LAUNCH
from tests.identity_and_secrets.landlord.launch_run.conftest import (
    COMMAND,
    OUTPUT,
    RUN_TIME_LIMIT_S,
    STEP,
    finished_body,
)

MALFORMED_VALUES = [
    ("command", "make test"),
    ("command", []),
    ("command", ()),
    ("command", None),
    ("command", {"make": "test"}),
    ("command", [""]),
    ("command", ["", "test"]),
    ("command", ["make", "te\x00st"]),
    ("command", ["make"] * (MOST_ARGUMENTS + 1)),
    ("command", ["make", "x" * (LONGEST_ARGUMENT + 1)]),
    ("command", ["make", 7]),
    ("command", ["make", None]),
    ("command", [b"make"]),
    ("command", ["make", "\ud800"]),
    ("step", 0),
    ("step", -1),
    ("step", True),
    ("step", 1.0),
    ("step", "1"),
    ("step", None),
    ("time_limit_s", 0),
    ("time_limit_s", LONGEST_TIME_LIMIT_S + 1),
    ("time_limit_s", False),
    ("time_limit_s", 60.0),
]


@pytest.mark.usefixtures("launched")
def test_finished_gives_the_exit_code_the_output_and_the_network(run):
    answer = run()
    assert answer.answer is Run.FINISHED
    assert (answer.exit_code, answer.timed_out) == (0, False)
    assert (answer.output, answer.output_cut, answer.network) == (OUTPUT, False, Network.OPEN)
    assert (answer.refusal, answer.reason) == (None, "")


@pytest.mark.usefixtures("launched")
def test_the_ask_is_one_post_of_the_four_values_with_the_credential_in_its_header(run, landlord):
    run()
    sent = landlord.sent[-1]
    assert (sent.method, sent.host, sent.path) == ("POST", HOST, RUN_PATH)
    assert sent.json == {
        "launch": LAUNCH,
        "step": STEP,
        "command": COMMAND,
        "time_limit_s": RUN_TIME_LIMIT_S,
    }
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"


def test_a_command_given_as_a_tuple_is_sent_as_a_list(run, landlord):
    landlord.answer(reply(FINISHED_STATUS, finished_body()))
    assert run(command=tuple(COMMAND)).answer is Run.FINISHED
    assert landlord.sent[0].json["command"] == COMMAND


@pytest.mark.parametrize("exit_code", [0, 1, 255])
def test_finished_gives_each_exit_code_the_contract_allows(run, landlord, exit_code):
    landlord.answer(reply(FINISHED_STATUS, finished_body(exit_code=exit_code)))
    answer = run()
    assert answer.answer is Run.FINISHED
    assert (answer.exit_code, answer.timed_out) == (exit_code, False)


def test_a_command_stopped_at_its_time_limit_is_timed_out_with_no_exit_code(run, landlord):
    landlord.answer(reply(FINISHED_STATUS, finished_body(exit_code=None)))
    answer = run()
    assert answer.answer is Run.FINISHED
    assert (answer.exit_code, answer.timed_out) == (None, True)


@pytest.mark.parametrize("cut", [True, False])
def test_finished_says_whether_the_output_was_cut(run, landlord, cut):
    output = "é" * (MOST_OUTPUT_BYTES // 2)
    landlord.answer(reply(FINISHED_STATUS, finished_body(output=output, output_cut=cut)))
    answer = run()
    assert (answer.output, answer.output_cut) == (output, cut)


@pytest.mark.parametrize("network", list(Network))
def test_finished_gives_the_launchs_network_while_the_command_ran(run, landlord, network):
    landlord.answer(reply(FINISHED_STATUS, finished_body(network=network.value)))
    assert run().network is network


@pytest.mark.usefixtures("launched")
def test_a_command_run_after_the_close_ran_with_the_network_closed(run, close):
    close()
    assert run().network is Network.CLOSED


def test_still_running_gives_nothing_more(run, landlord):
    landlord.answer(reply(RUNNING_STATUS, {"launch": LAUNCH, "step": STEP}))
    answer = run()
    assert answer.answer is Run.RUNNING
    assert (answer.exit_code, answer.timed_out, answer.output, answer.network) == (None,) * 4


@pytest.mark.usefixtures("launched")
def test_a_launch_removed_is_gone(run, caller):
    caller.remove_launch(LAUNCH)
    answer = run()
    assert answer.answer is Run.GONE
    assert (answer.output, answer.refusal, answer.reason) == (None, None, "")


def test_a_launch_the_landlord_didnt_create_for_this_client_is_refused(run, landlord):
    answer = run(launch=OTHER_LAUNCH)
    assert answer.answer is Run.REFUSED
    assert answer.refusal is Refusal.NOT_ON_THE_LIST
    assert len(landlord.sent) == 1


@pytest.mark.parametrize(
    "launch", ["", "Launch-1", "-launch", "launch_1", "a/launch", "a" * 64, 7, None]
)
def test_a_launch_name_of_the_wrong_shape_is_refused_and_nothing_is_read_or_sent(
    run, landlord, placed, launch
):
    answer = run(launch=launch)
    assert answer.answer is Run.REFUSED
    assert answer.refusal is Refusal.NOT_A_NAME
    assert landlord.sent == []
    assert placed.reads == 0


@pytest.mark.parametrize(("key", "value"), MALFORMED_VALUES)
def test_a_value_of_another_shape_raises_and_nothing_is_read_or_sent(
    run, landlord, placed, key, value
):
    with pytest.raises(ValueError) as raised:
        run(**{key: value})
    assert "\x00" not in str(raised.value)
    assert landlord.sent == []
    assert placed.reads == 0


def test_the_bounds_themselves_are_allowed(run, landlord):
    command = ["make", *(["x" * LONGEST_ARGUMENT] * (MOST_ARGUMENTS - 1))]
    landlord.answer(reply(FINISHED_STATUS, finished_body(command=command)))
    assert run(command=command, time_limit_s=LONGEST_TIME_LIMIT_S).answer is Run.FINISHED


@pytest.mark.parametrize(
    ("answer", "says"),
    [
        (CredentialAnswer(Read.NOT_THERE), "isn't there"),
        (CredentialAnswer(Read.COULDNT_CHECK, reason="the file can't be read"), "couldn't be read"),
        ("not an answer", "isn't an answer"),
    ],
)
def test_a_credential_that_isnt_the_value_couldnt_check_and_sends_nothing(
    run, landlord, placed, answer, says
):
    placed.answer = answer
    result = run()
    assert result.answer is Run.COULDNT_CHECK
    assert says in result.reason
    assert landlord.sent == []


def test_a_credential_source_that_raises_couldnt_check_naming_only_the_type(run, landlord, placed):
    placed.raises = OSError("the placed file at /a/made-up/path")
    result = run()
    assert result.answer is Run.COULDNT_CHECK
    assert "OSError" in result.reason
    assert "made-up/path" not in result.reason
    assert landlord.sent == []


def test_no_answer_couldnt_check(run, landlord):
    landlord.raises = TimeoutError("timed out")
    result = run()
    assert result.answer is Run.COULDNT_CHECK
    assert "no answer" in result.reason
    assert len(landlord.sent) == 1


@pytest.mark.usefixtures("guard_refuses")
def test_the_guard_refusing_the_ask_couldnt_check(run, landlord):
    result = run()
    assert result.answer is Run.COULDNT_CHECK
    assert "the guard refused" in result.reason
    assert landlord.sent == []


@pytest.mark.parametrize("status", [201, 204, 400, 401, 404, 409, 429, 500, 503])
def test_a_status_the_contract_doesnt_name_couldnt_check(run, landlord, status):
    landlord.answer(reply(status, finished_body()))
    result = run()
    assert result.answer is Run.COULDNT_CHECK
    assert str(status) in result.reason
    assert result.output is None


def test_the_refusal_is_the_one_the_contract_gives(run, landlord):
    landlord.answer(reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value}))
    assert run().refusal is Refusal.NOT_ON_THE_LIST


def test_gone_is_exactly_the_launch_asked(run, landlord):
    landlord.answer(reply(ENDED_STATUS, {"launch": LAUNCH}))
    assert run().answer is Run.GONE


def test_an_answer_is_never_read_as_true_or_false(run, landlord):
    landlord.answer(reply(FINISHED_STATUS, finished_body()))
    with pytest.raises(TypeError):
        bool(run())
    with pytest.raises(TypeError):
        bool(Run.FINISHED)
    with pytest.raises(TypeError):
        bool(Network.OPEN)


FINISHED: dict[str, Any] = {
    "answer": Run.FINISHED,
    "exit_code": 0,
    "timed_out": False,
    "output": OUTPUT,
    "output_cut": False,
    "network": Network.OPEN,
}


@pytest.mark.parametrize(
    "fields",
    [
        FINISHED | {"answer": "finished"},
        FINISHED | {"exit_code": 256},
        FINISHED | {"exit_code": -1},
        FINISHED | {"exit_code": True},
        FINISHED | {"exit_code": 1.0},
        FINISHED | {"exit_code": None},
        FINISHED | {"timed_out": True},
        FINISHED | {"exit_code": None, "timed_out": False},
        FINISHED | {"timed_out": None},
        FINISHED | {"timed_out": 0},
        FINISHED | {"output": None},
        FINISHED | {"output": b"ran"},
        FINISHED | {"output": "x" * (MOST_OUTPUT_BYTES + 1)},
        FINISHED | {"output": "\ud800"},
        FINISHED | {"output_cut": None},
        FINISHED | {"output_cut": 1},
        FINISHED | {"network": None},
        FINISHED | {"network": "open"},
        FINISHED | {"reason": "x"},
        FINISHED | {"refusal": Refusal.NOT_A_NAME},
        {"answer": Run.RUNNING, "exit_code": 0},
        {"answer": Run.RUNNING, "timed_out": False},
        {"answer": Run.GONE, "output": ""},
        {"answer": Run.GONE, "output_cut": False},
        {"answer": Run.GONE, "network": Network.CLOSED},
        {"answer": Run.REFUSED},
        {"answer": Run.REFUSED, "refusal": "not_a_name"},
        {"answer": Run.REFUSED, "refusal": Refusal.NOT_A_NAME, "output": ""},
        {"answer": Run.COULDNT_CHECK},
        {"answer": Run.COULDNT_CHECK, "reason": " "},
        {"answer": Run.COULDNT_CHECK, "reason": 7},
        {"answer": Run.COULDNT_CHECK, "reason": "x", "exit_code": 1},
        {"answer": Run.COULDNT_CHECK, "reason": "x", "refusal": Refusal.NOT_ON_THE_LIST},
    ],
)
def test_an_answer_holds_only_what_its_kind_gives(fields: dict[str, Any]):
    with pytest.raises(ValueError):
        RunAnswer(**fields)


@pytest.mark.parametrize(
    "fields",
    [
        FINISHED,
        FINISHED | {"exit_code": None, "timed_out": True, "output_cut": True},
        FINISHED | {"output": "", "network": Network.CLOSED},
        {"answer": Run.RUNNING},
        {"answer": Run.GONE},
        {"answer": Run.REFUSED, "refusal": Refusal.NOT_ON_THE_LIST},
        {"answer": Run.COULDNT_CHECK, "reason": "the landlord gave no answer"},
    ],
)
def test_each_kind_of_answer_can_be_made_with_what_it_gives(fields: dict[str, Any]):
    assert RunAnswer(**fields).answer is fields["answer"]
