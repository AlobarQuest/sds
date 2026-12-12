"""The health read as a call: the ask and the reply both ways, for each of the read's three
answers, and a couldn't check in fixed words for each reply of another shape."""

import json

import pytest

from sds.checks.result import Answer
from sds.modules.health.answers import HealthAnswer
from sds.modules.health.call import (
    COULDNT_READ,
    FAILED_READ,
    MODULE,
    REASONS,
    ask,
    asked,
    read_reply,
    reply,
)
from tests.modules.health.conftest import HOST, MARKER, PATH, malformed_replies

MALFORMED = malformed_replies(MARKER)
NOT_HOSTS = ["", f"{HOST}:8443", HOST.upper(), "localhost", f"{HOST} ", None, 7]
NOT_PATHS = ["", "api/health", f"{PATH} ", f"{PATH}?x=1", None, 7]
PASSED = HealthAnswer(Answer.PASSED)
FAILED = HealthAnswer(Answer.FAILED, reason=f"{MARKER} the reader's words")
COULDNT = HealthAnswer(Answer.COULDNT_CHECK, reason=f"{MARKER} the reader's words")


def test_a_read_is_a_call_to_the_health_module():
    assert MODULE == "health"


def test_the_ask_comes_back_as_its_host_and_path():
    assert asked(ask(HOST, PATH)) == (HOST, PATH)


def test_the_ask_names_only_the_host_and_the_path():
    assert json.loads(ask(HOST, PATH)) == {"host": HOST, "path": PATH}


@pytest.mark.parametrize("host", NOT_HOSTS)
def test_an_ask_names_only_a_host(host):
    with pytest.raises(ValueError):
        ask(host, PATH)


@pytest.mark.parametrize("path", NOT_PATHS)
def test_an_ask_names_only_a_path(path):
    with pytest.raises(ValueError):
        ask(HOST, path)


@pytest.mark.parametrize(
    "text",
    [
        None,
        ask(HOST, PATH).encode(),
        "",
        f"not json {MARKER}",
        json.dumps([MARKER]),
        json.dumps({"host": HOST}),
        json.dumps({"path": PATH}),
        json.dumps({"host": HOST, "path": PATH, "detail": MARKER}),
        json.dumps({"host": f"{MARKER}:1", "path": PATH}),
        json.dumps({"host": HOST, "path": MARKER}),
        json.dumps({"host": [MARKER], "path": PATH}),
        ask(HOST, PATH)[:-1] + f',"host":"{MARKER}"}}',
    ],
)
def test_an_ask_of_another_shape_is_refused_without_repeating_it(text):
    with pytest.raises(ValueError) as refused:
        asked(text)
    assert MARKER not in str(refused.value)


def test_passed_comes_back_as_passed():
    assert read_reply(reply(HOST, PATH, PASSED), HOST, PATH) == PASSED


def test_failed_comes_back_with_the_fixed_reason_not_the_readers():
    read = read_reply(reply(HOST, PATH, FAILED), HOST, PATH)
    assert read == HealthAnswer(Answer.FAILED, reason=FAILED_READ)


def test_couldnt_check_comes_back_with_the_fixed_reason_not_the_readers():
    read = read_reply(reply(HOST, PATH, COULDNT), HOST, PATH)
    assert read == HealthAnswer(Answer.COULDNT_CHECK, reason=COULDNT_READ)


@pytest.mark.parametrize(
    ("answer", "value"),
    [(PASSED, "passed"), (FAILED, "failed"), (COULDNT, "couldn't check")],
)
def test_a_reply_holds_the_host_the_path_and_the_answer_by_its_value(answer, value):
    assert json.loads(reply(HOST, PATH, answer)) == {"host": HOST, "path": PATH, "answer": value}


def test_the_same_answer_gives_the_same_text():
    other = HealthAnswer(Answer.FAILED, reason="another reason")
    assert reply(HOST, PATH, FAILED) == reply(HOST, PATH, other)


@pytest.mark.parametrize("answer", [None, "passed", Answer.PASSED, {"answer": "passed"}])
def test_a_reply_holds_only_a_health_answer(answer):
    with pytest.raises(ValueError):
        reply(HOST, PATH, answer)


@pytest.mark.parametrize(
    ("host", "path"), [(each, PATH) for each in NOT_HOSTS] + [(HOST, each) for each in NOT_PATHS]
)
def test_a_reply_and_its_read_name_only_a_host_and_a_path(host, path):
    with pytest.raises(ValueError):
        reply(host, path, PASSED)
    with pytest.raises(ValueError):
        read_reply(reply(HOST, PATH, PASSED), host, path)


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_a_reply_of_another_shape_couldnt_check_in_fixed_words(text):
    read = read_reply(text, HOST, PATH)
    assert read.answer is Answer.COULDNT_CHECK
    assert read.reason in REASONS
