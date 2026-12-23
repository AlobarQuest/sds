"""The landlord caller's ask to start a launch: started, ended, refused, or couldn't check."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from sds.identity_and_secrets.landlord_launch import (
    ENDED_STATUS,
    EXPIRY_ALLOWANCE,
    LONGEST_TIME_LIMIT_S,
    MOST_CPU_MILLICORES,
    MOST_MEMORY_MIB,
    START_PATH,
    START_STATUS,
    Remove,
    Start,
    StartAnswer,
)
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    Refusal,
)
from sds.identity_and_secrets.placed_file import CredentialAnswer
from sds.identity_and_secrets.store import Read
from tests.identity_and_secrets.landlord.conftest import (
    CREDENTIAL,
    HOST,
    MERGED,
    NOW,
    reply,
)
from tests.identity_and_secrets.landlord.launch.conftest import (
    EXPIRY,
    LAUNCH,
    NUMBER,
    ROUND,
    START,
    TIME_LIMIT_S,
    WORK,
    started_body,
)

MALFORMED_VALUES = [
    ("work", ""),
    ("work", " "),
    ("work", None),
    ("work", 7),
    ("work", "\ud800"),
    ("round", 0),
    ("round", -1),
    ("round", True),
    ("round", 2.0),
    ("round", "2"),
    ("round", None),
    ("number", 0),
    ("number", False),
    ("number", 1.0),
    ("commit", MERGED[:39]),
    ("commit", MERGED.upper()),
    ("commit", MERGED + "0"),
    ("commit", None),
    ("cpu_millicores", 0),
    ("cpu_millicores", MOST_CPU_MILLICORES + 1),
    ("cpu_millicores", True),
    ("cpu_millicores", 1.5),
    ("memory_mib", 0),
    ("memory_mib", MOST_MEMORY_MIB + 1),
    ("memory_mib", "4096"),
    ("time_limit_s", 0),
    ("time_limit_s", LONGEST_TIME_LIMIT_S + 1),
    ("time_limit_s", None),
]


def test_started_gives_the_landlords_name_for_the_launch_and_its_expiry(start):
    answer = start()
    assert answer.answer is Start.STARTED
    assert (answer.launch, answer.expires_at) == (LAUNCH, EXPIRY)
    assert answer.refusal is None
    assert answer.reason == ""


def test_the_ask_is_one_post_with_exactly_the_nine_keys_and_the_credential_in_its_header(
    start, landlord
):
    start()
    [sent] = landlord.sent
    assert (sent.method, sent.host, sent.path) == ("POST", HOST, START_PATH)
    assert sent.json == START
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"


def test_each_limit_at_its_ceiling_and_at_one_is_sent(start, landlord):
    most = {
        "cpu_millicores": MOST_CPU_MILLICORES,
        "memory_mib": MOST_MEMORY_MIB,
        "time_limit_s": LONGEST_TIME_LIMIT_S,
    }
    least = dict.fromkeys(most, 1)
    assert start(**most).answer is Start.STARTED
    assert start(**least).answer is Start.STARTED
    assert [sent.json for sent in landlord.sent] == [START | most, START | least]


def test_ended_is_a_launch_removed_since_and_gives_nothing_else(start, landlord):
    landlord.answer(reply(ENDED_STATUS, {"work": WORK, "round": ROUND, "number": NUMBER}))
    answer = start()
    assert answer.answer is Start.ENDED
    assert (answer.launch, answer.expires_at, answer.refusal, answer.reason) == (
        None,
        None,
        None,
        "",
    )


def test_a_start_after_its_launch_was_removed_is_ended_and_a_new_number_starts(
    start, remove, landlord
):
    first = start()
    assert remove(first.launch).answer is Remove.REMOVED
    assert start().answer is Start.ENDED
    again = start(number=NUMBER + 1)
    assert again.answer is Start.STARTED
    assert again.launch != first.launch


def test_a_repository_not_on_the_clients_list_is_refused(start, landlord):
    answer = start(repository="client-b-app")
    assert answer.answer is Start.REFUSED
    assert answer.refusal is Refusal.NOT_ON_THE_LIST
    assert (answer.launch, answer.expires_at) == (None, None)
    assert len(landlord.sent) == 1


@pytest.mark.parametrize(
    "repository", ["", "Client-A-App", "-client-a", "client_a", "client-a/app", "a" * 64, 7, None]
)
def test_a_repository_name_of_the_wrong_shape_is_refused_and_nothing_is_read_or_sent(
    start, landlord, placed, repository
):
    answer = start(repository=repository)
    assert answer.answer is Start.REFUSED
    assert answer.refusal is Refusal.NOT_A_NAME
    assert landlord.sent == []
    assert placed.reads == 0


@pytest.mark.parametrize(("key", "value"), MALFORMED_VALUES)
def test_a_value_of_another_shape_raises_and_nothing_is_read_or_sent(
    start, landlord, placed, key, value
):
    with pytest.raises(ValueError):
        start(**{key: value})
    assert landlord.sent == []
    assert placed.reads == 0


def test_a_bad_value_raises_even_with_a_bad_repository_name(start, landlord):
    with pytest.raises(ValueError):
        start(repository="Not A Name", round=0)
    assert landlord.sent == []


@pytest.mark.parametrize("now", [datetime(2026, 12, 5, 17, 0), "2026-12-05T17:00:00+00:00", None])
def test_a_time_asked_without_a_zone_raises_and_nothing_is_sent(start, landlord, now):
    with pytest.raises(ValueError):
        start(now=now)
    assert landlord.sent == []


@pytest.mark.parametrize(
    ("answer", "says"),
    [
        (CredentialAnswer(Read.NOT_THERE), "isn't there"),
        (CredentialAnswer(Read.COULDNT_CHECK, reason="the file can't be read"), "couldn't be read"),
        ("not an answer", "isn't an answer"),
    ],
)
def test_a_credential_that_isnt_the_value_couldnt_check_and_sends_nothing(
    start, landlord, placed, answer, says
):
    placed.answer = answer
    result = start()
    assert result.answer is Start.COULDNT_CHECK
    assert says in result.reason
    assert landlord.sent == []


def test_a_credential_source_that_raises_couldnt_check_naming_only_the_type(
    start, landlord, placed
):
    placed.raises = OSError("the placed file at /a/made-up/path")
    result = start()
    assert result.answer is Start.COULDNT_CHECK
    assert "OSError" in result.reason
    assert "made-up/path" not in result.reason
    assert landlord.sent == []


def test_no_answer_couldnt_check(start, landlord):
    landlord.raises = TimeoutError("timed out")
    result = start()
    assert result.answer is Start.COULDNT_CHECK
    assert "no answer" in result.reason
    assert len(landlord.sent) == 1


def test_a_work_that_holds_the_credential_couldnt_check_and_sends_nothing(start, landlord):
    result = start(work=f"work {CREDENTIAL}")
    assert result.answer is Start.COULDNT_CHECK
    assert CREDENTIAL not in repr(result)
    assert landlord.sent == []


@pytest.mark.usefixtures("guard_refuses")
def test_the_guard_refusing_the_ask_couldnt_check(start, landlord):
    result = start()
    assert result.answer is Start.COULDNT_CHECK
    assert "the guard refused" in result.reason
    assert landlord.sent == []


@pytest.mark.parametrize("status", [201, 202, 204, 400, 401, 404, 409, 429, 500, 503])
def test_a_status_the_contract_doesnt_name_couldnt_check(start, landlord, status):
    landlord.answer(reply(status, started_body()))
    result = start()
    assert result.answer is Start.COULDNT_CHECK
    assert str(status) in result.reason
    assert (result.launch, result.expires_at) == (None, None)


def test_the_refusal_is_the_one_the_contract_gives(start, landlord):
    landlord.answer(reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value}))
    assert start().refusal is Refusal.NOT_ON_THE_LIST


def test_a_started_reply_in_any_order_with_any_zone_is_started(start, landlord):
    eastern = EXPIRY.astimezone(datetime.now(UTC).astimezone().tzinfo)
    body = dict(reversed(started_body(expires_at=eastern.isoformat()).items()))
    landlord.answer(reply(START_STATUS, body))
    answer = start()
    assert answer.answer is Start.STARTED
    assert answer.expires_at == EXPIRY


def test_an_expiry_at_the_limit_plus_the_allowance_is_started(start, landlord):
    latest = NOW + timedelta(seconds=TIME_LIMIT_S) + EXPIRY_ALLOWANCE
    landlord.answer(reply(START_STATUS, started_body(expires_at=latest.isoformat())))
    assert start().expires_at == latest


@pytest.mark.parametrize(
    ("expires_after", "answer"),
    [
        (600 + TIME_LIMIT_S, Start.STARTED),
        (600 + TIME_LIMIT_S + 120, Start.COULDNT_CHECK),
        (599, Start.COULDNT_CHECK),
    ],
    ids=["a limit after the reply", "past the limit and the allowance", "expired by the reply"],
)
def test_an_expiry_is_judged_from_when_a_slow_starts_reply_came(
    start, landlord, monkeypatch, expires_after, answer
):
    moments = iter([1000.0, 1600.0])
    monkeypatch.setattr("sds.identity_and_secrets.landlord.monotonic", lambda: next(moments))
    expiry = NOW + timedelta(seconds=expires_after)
    landlord.answer(reply(START_STATUS, started_body(expires_at=expiry.isoformat())))
    assert start().answer is answer


def test_an_answer_is_never_read_as_true_or_false(start):
    with pytest.raises(TypeError):
        bool(start())
    with pytest.raises(TypeError):
        bool(Start.STARTED)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": "started", "launch": LAUNCH, "expires_at": EXPIRY},
        {"answer": Start.STARTED},
        {"answer": Start.STARTED, "launch": LAUNCH},
        {"answer": Start.STARTED, "expires_at": EXPIRY},
        {"answer": Start.STARTED, "launch": "Not A Name", "expires_at": EXPIRY},
        {"answer": Start.STARTED, "launch": LAUNCH, "expires_at": EXPIRY.replace(tzinfo=None)},
        {"answer": Start.STARTED, "launch": LAUNCH, "expires_at": EXPIRY.isoformat()},
        {"answer": Start.STARTED, "launch": LAUNCH, "expires_at": EXPIRY, "reason": "x"},
        {
            "answer": Start.STARTED,
            "launch": LAUNCH,
            "expires_at": EXPIRY,
            "refusal": Refusal.NOT_A_NAME,
        },
        {"answer": Start.ENDED, "launch": LAUNCH},
        {"answer": Start.ENDED, "expires_at": EXPIRY},
        {"answer": Start.ENDED, "reason": "x"},
        {"answer": Start.REFUSED},
        {"answer": Start.REFUSED, "refusal": "not_a_name"},
        {"answer": Start.REFUSED, "refusal": Refusal.NOT_A_NAME, "launch": LAUNCH},
        {"answer": Start.COULDNT_CHECK},
        {"answer": Start.COULDNT_CHECK, "reason": " "},
        {"answer": Start.COULDNT_CHECK, "reason": 7},
        {"answer": Start.COULDNT_CHECK, "reason": "x", "launch": LAUNCH},
        {"answer": Start.COULDNT_CHECK, "reason": "x", "refusal": Refusal.NOT_ON_THE_LIST},
    ],
)
def test_an_answer_holds_only_what_its_kind_gives(fields: dict[str, Any]):
    with pytest.raises(ValueError):
        StartAnswer(**fields)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": Start.STARTED, "launch": LAUNCH, "expires_at": EXPIRY},
        {"answer": Start.ENDED},
        {"answer": Start.REFUSED, "refusal": Refusal.NOT_ON_THE_LIST},
        {"answer": Start.COULDNT_CHECK, "reason": "the landlord gave no answer"},
    ],
)
def test_each_kind_of_answer_can_be_made_with_what_it_gives(fields: dict[str, Any]):
    assert StartAnswer(**fields).answer is fields["answer"]
