"""The running-commit read as a call: the ask and the reply both ways, for each of the read's
answers, and a couldn't check in fixed words for each reply of another shape."""

import json

import pytest

from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.modules.running_commit.call import (
    COULDNT_READ,
    MODULE,
    REASONS,
    ask,
    asked,
    read_reply,
    reply,
)
from tests.modules.running_commit.conftest import (
    COMMIT,
    HOST,
    MARKER,
    OTHER_COMMIT,
    PATH,
    malformed_replies,
)

MALFORMED = malformed_replies(MARKER)
NOT_HOSTS = ["", f"{HOST}:8443", HOST.upper(), "localhost", f"{HOST} ", None, 7]
NOT_PATHS = ["", "api/health", f"{PATH} ", f"{PATH}?x=1", None, 7]
REPORTED = RunningCommitAnswer(Report.REPORTED, commit=COMMIT)
COULDNT = RunningCommitAnswer(Report.COULDNT_CHECK, reason=f"{MARKER} the reader's words")


def test_a_read_is_a_call_to_the_running_commit_module():
    assert MODULE == "running-commit"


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


def test_reported_comes_back_with_its_commit():
    assert read_reply(reply(HOST, PATH, REPORTED), HOST, PATH) == REPORTED


def test_couldnt_check_comes_back_with_the_fixed_reason_not_the_readers():
    read = read_reply(reply(HOST, PATH, COULDNT), HOST, PATH)
    assert read == RunningCommitAnswer(Report.COULDNT_CHECK, reason=COULDNT_READ)


def test_a_reply_holds_the_host_the_path_the_answer_and_only_when_reported_the_commit():
    assert json.loads(reply(HOST, PATH, REPORTED)) == {
        "host": HOST,
        "path": PATH,
        "answer": "reported",
        "commit": COMMIT,
    }
    assert json.loads(reply(HOST, PATH, COULDNT)) == {
        "host": HOST,
        "path": PATH,
        "answer": "couldn't check",
    }


def test_the_same_answer_gives_the_same_text():
    one = RunningCommitAnswer(Report.COULDNT_CHECK, reason="one reason")
    other = RunningCommitAnswer(Report.COULDNT_CHECK, reason="another reason")
    assert reply(HOST, PATH, one) == reply(HOST, PATH, other)
    assert reply(HOST, PATH, REPORTED) == reply(
        HOST, PATH, RunningCommitAnswer(Report.REPORTED, commit=COMMIT)
    )


@pytest.mark.parametrize("answer", [None, "reported", Report.REPORTED, {"answer": "reported"}])
def test_a_reply_holds_only_a_running_commit_answer(answer):
    with pytest.raises(ValueError):
        reply(HOST, PATH, answer)


@pytest.mark.parametrize(
    ("host", "path"), [(each, PATH) for each in NOT_HOSTS] + [(HOST, each) for each in NOT_PATHS]
)
def test_a_reply_and_its_read_name_only_a_host_and_a_path(host, path):
    with pytest.raises(ValueError):
        reply(host, path, REPORTED)
    with pytest.raises(ValueError):
        read_reply(reply(HOST, PATH, REPORTED), host, path)


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_a_reply_of_another_shape_couldnt_check_in_fixed_words(text):
    read = read_reply(text, HOST, PATH)
    assert read.answer is Report.COULDNT_CHECK
    assert read.commit is None
    assert read.reason in REASONS


def test_the_read_gives_the_commit_and_compares_it_with_nothing():
    other = RunningCommitAnswer(Report.REPORTED, commit=OTHER_COMMIT)
    assert read_reply(reply(HOST, PATH, other), HOST, PATH) == other
