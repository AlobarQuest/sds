"""The landlord's launch asks as calls: each ask and reply both ways, for each answer, and a
couldn't check in fixed words for each reply of another shape."""

import json
import secrets
from dataclasses import replace
from datetime import timedelta

import pytest

from sds.identity_and_secrets.landlord_launch import (
    Remove,
    RemoveAnswer,
    Start,
    StartAnswer,
)
from sds.identity_and_secrets.launch_call import (
    COULDNT_REMOVE,
    COULDNT_START,
    REASONS,
    read_remove_reply,
    read_start_reply,
    remove_ask,
    remove_asked,
    remove_reply,
    start_ask,
    start_asked,
    start_reply,
)
from tests.identity_and_secrets.landlord.conftest import NOW, RESOURCE_NAME
from tests.identity_and_secrets.landlord.launch.conftest import (
    ASKED,
    EXPIRY,
    LAUNCH,
    MARKER,
    OTHER_LAUNCH,
    REMOVE_ANSWERS,
    START,
    START_ANSWERS,
    malformed_remove,
    malformed_start,
)

MALFORMED_START = malformed_start(MARKER)
SECOND = timedelta(seconds=1)
MALFORMED_REMOVE = malformed_remove(MARKER)
NOT_NAMES = ["", RESOURCE_NAME.upper(), f"{RESOURCE_NAME} ", "-app", None, 7]


def test_the_start_ask_comes_back_as_the_launch_it_names():
    made = replace(
        ASKED,
        work=f"work {secrets.token_hex(4)} ünïcode 🙂",
        round=secrets.randbelow(50) + 1,
        repository=f"app-{secrets.token_hex(4)}",
    )
    assert start_asked(start_ask(made)) == made


def test_the_start_ask_holds_exactly_the_nine_values():
    assert json.loads(start_ask(ASKED)) == START


@pytest.mark.parametrize("repository", NOT_NAMES)
def test_a_start_ask_names_only_a_landlord_name(repository):
    with pytest.raises(ValueError):
        start_ask(replace(ASKED, repository=repository))


@pytest.mark.parametrize("asked", [None, START, json.dumps(START)])
def test_a_start_ask_is_made_only_from_a_start_ask(asked):
    with pytest.raises(ValueError):
        start_ask(asked)


def _asking(**changed: object) -> str:
    return json.dumps(START | changed)


@pytest.mark.parametrize(
    "text",
    [
        None,
        start_ask(ASKED).encode(),
        "",
        f"not json {MARKER}",
        json.dumps([MARKER]),
        json.dumps({key: value for key, value in START.items() if key != "image"}),
        _asking(detail=MARKER),
        _asking(work=[MARKER]),
        _asking(work=" "),
        _asking(round=0),
        _asking(round=True),
        _asking(number=1.0),
        _asking(image=f"{MARKER}:latest"),
        _asking(repository=f"{MARKER} !"),
        _asking(commit=MARKER),
        _asking(cpu_millicores=MARKER),
        _asking(memory_mib=-1),
        _asking(time_limit_s=10**9),
        start_ask(ASKED)[:-1] + f',"work":"{MARKER}"}}',
    ],
)
def test_a_start_ask_of_another_shape_is_refused_without_repeating_it(text):
    with pytest.raises(ValueError) as refused:
        start_asked(text)
    assert MARKER not in str(refused.value)


@pytest.mark.parametrize("answer", START_ANSWERS.values(), ids=START_ANSWERS.keys())
def test_each_start_answer_comes_back_as_it_was(answer):
    read = read_start_reply(start_reply(ASKED, answer), ASKED, NOW)
    assert (read.answer, read.launch, read.expires_at, read.refusal) == (
        answer.answer,
        answer.launch,
        answer.expires_at,
        answer.refusal,
    )


@pytest.mark.parametrize("answer", START_ANSWERS.values(), ids=START_ANSWERS.keys())
def test_a_start_reply_holds_the_launch_asked_the_answer_and_what_its_kind_gives(answer):
    given: dict[str, object] = {}
    if answer.answer is Start.STARTED:
        given = {"launch": LAUNCH, "expires_at": EXPIRY.isoformat()}
    if answer.refusal is not None:
        given = {"refused": answer.refusal.value}
    names = {key: START[key] for key in ("work", "round", "number")}
    assert json.loads(start_reply(ASKED, answer)) == names | {"answer": answer.answer.value} | given


def test_couldnt_check_comes_back_with_the_fixed_reason_for_each_ask():
    start = read_start_reply(start_reply(ASKED, START_ANSWERS["couldn't check"]), ASKED, NOW)
    assert start == StartAnswer(Start.COULDNT_CHECK, reason=COULDNT_START)
    remove = read_remove_reply(remove_reply(LAUNCH, REMOVE_ANSWERS["couldn't check"]), LAUNCH)
    assert remove == RemoveAnswer(Remove.COULDNT_CHECK, reason=COULDNT_REMOVE)


def test_the_same_answer_gives_the_same_text():
    one = StartAnswer(Start.COULDNT_CHECK, reason="one reason")
    other = StartAnswer(Start.COULDNT_CHECK, reason="another reason")
    assert start_reply(ASKED, one) == start_reply(ASKED, other)
    one, other = (RemoveAnswer(Remove.COULDNT_CHECK, reason=each) for each in ("one", "other"))
    assert remove_reply(LAUNCH, one) == remove_reply(LAUNCH, other)


@pytest.mark.parametrize(
    "answer", [None, "started", Start.STARTED, RemoveAnswer(Remove.REMOVED, launch=LAUNCH)]
)
def test_a_start_reply_holds_only_a_starts_answer(answer):
    with pytest.raises(ValueError):
        start_reply(ASKED, answer)


@pytest.mark.parametrize("asked", [None, START, LAUNCH])
def test_a_start_reply_and_its_read_are_about_a_start_ask(asked):
    with pytest.raises(ValueError):
        start_reply(asked, START_ANSWERS["ended"])
    with pytest.raises(ValueError):
        read_start_reply(start_reply(ASKED, START_ANSWERS["ended"]), asked, NOW)


@pytest.mark.parametrize("text", MALFORMED_START.values(), ids=MALFORMED_START.keys())
def test_a_start_reply_of_another_shape_couldnt_check_in_fixed_words(text):
    read = read_start_reply(text, ASKED, NOW)
    assert read.answer is Start.COULDNT_CHECK
    assert read.reason in REASONS
    assert MARKER not in read.reason


@pytest.mark.parametrize("answer", START_ANSWERS.values(), ids=START_ANSWERS.keys())
@pytest.mark.parametrize("changed", [{"work": "work-other"}, {"round": 3}, {"number": 2}])
def test_a_start_reply_about_another_work_round_or_number_couldnt_check(answer, changed):
    read = read_start_reply(start_reply(replace(ASKED, **changed), answer), ASKED, NOW)
    assert read.answer is Start.COULDNT_CHECK
    assert read.reason in REASONS


def test_a_start_reply_read_later_but_before_its_expiry_is_started():
    read = read_start_reply(start_reply(ASKED, START_ANSWERS["started"]), ASKED, EXPIRY - SECOND)
    assert (read.answer, read.launch, read.expires_at) == (Start.STARTED, LAUNCH, EXPIRY)


@pytest.mark.parametrize("now", [None, NOW.replace(tzinfo=None), NOW.isoformat()])
def test_a_start_reply_is_read_at_a_zoned_time(now):
    with pytest.raises(ValueError):
        read_start_reply(start_reply(ASKED, START_ANSWERS["ended"]), ASKED, now)


def test_the_remove_ask_comes_back_as_the_launch_it_names():
    launch = f"launch-{secrets.token_hex(4)}"
    assert json.loads(remove_ask(launch)) == {"launch": launch}
    assert remove_asked(remove_ask(launch)) == launch


@pytest.mark.parametrize("launch", NOT_NAMES)
def test_a_remove_ask_names_only_a_landlord_name(launch):
    with pytest.raises(ValueError):
        remove_ask(launch)


@pytest.mark.parametrize(
    "text",
    [
        None,
        remove_ask(LAUNCH).encode(),
        "",
        f"not json {MARKER}",
        json.dumps([MARKER]),
        json.dumps({}),
        json.dumps({"launch": LAUNCH, "detail": MARKER}),
        json.dumps({"launch": f"{MARKER} !"}),
        json.dumps({"launch": [MARKER]}),
        remove_ask(LAUNCH)[:-1] + f',"launch":"{MARKER}"}}',
    ],
)
def test_a_remove_ask_of_another_shape_is_refused_without_repeating_it(text):
    with pytest.raises(ValueError) as refused:
        remove_asked(text)
    assert MARKER not in str(refused.value)


@pytest.mark.parametrize("answer", REMOVE_ANSWERS.values(), ids=REMOVE_ANSWERS.keys())
def test_each_remove_answer_comes_back_as_it_was(answer):
    read = read_remove_reply(remove_reply(LAUNCH, answer), LAUNCH)
    assert (read.answer, read.launch, read.refusal) == (
        answer.answer,
        answer.launch,
        answer.refusal,
    )


@pytest.mark.parametrize("answer", REMOVE_ANSWERS.values(), ids=REMOVE_ANSWERS.keys())
def test_a_remove_reply_holds_the_launch_the_answer_and_a_refusals_value(answer):
    refused = {} if answer.refusal is None else {"refused": answer.refusal.value}
    assert (
        json.loads(remove_reply(LAUNCH, answer))
        == {"launch": LAUNCH, "answer": answer.answer.value} | refused
    )


@pytest.mark.parametrize(
    "answer",
    [
        None,
        "removed",
        Remove.REMOVED,
        StartAnswer(Start.ENDED),
        RemoveAnswer(Remove.REMOVED, launch=OTHER_LAUNCH),
        RemoveAnswer(Remove.ALREADY_GONE, launch=OTHER_LAUNCH),
    ],
)
def test_a_remove_reply_holds_only_a_removes_answer_about_the_launch_asked(answer):
    with pytest.raises(ValueError):
        remove_reply(LAUNCH, answer)


@pytest.mark.parametrize("launch", NOT_NAMES)
def test_a_remove_reply_and_its_read_name_only_a_landlord_name(launch):
    with pytest.raises(ValueError):
        remove_reply(launch, REMOVE_ANSWERS["couldn't check"])
    with pytest.raises(ValueError):
        read_remove_reply(remove_reply(LAUNCH, REMOVE_ANSWERS["removed"]), launch)


@pytest.mark.parametrize("text", MALFORMED_REMOVE.values(), ids=MALFORMED_REMOVE.keys())
def test_a_remove_reply_of_another_shape_couldnt_check_in_fixed_words(text):
    read = read_remove_reply(text, LAUNCH)
    assert read.answer is Remove.COULDNT_CHECK
    assert read.reason in REASONS
    assert MARKER not in read.reason


@pytest.mark.parametrize("answer", REMOVE_ANSWERS.values(), ids=REMOVE_ANSWERS.keys())
def test_a_remove_reply_about_another_launch_couldnt_check(answer):
    if answer.launch is not None:
        answer = replace(answer, launch=OTHER_LAUNCH)
    read = read_remove_reply(remove_reply(OTHER_LAUNCH, answer), LAUNCH)
    assert read.answer is Remove.COULDNT_CHECK
    assert read.reason in REASONS
