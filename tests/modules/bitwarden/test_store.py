"""The Bitwarden store: the parts it's built from, and its three answers."""

import dataclasses
import threading
import uuid

import pytest
from bitwarden_sdk import ResponseForSecretResponse

from sds.identity_and_secrets.store import Read, StoreAnswer, read
from sds.identity_and_secrets.values import SecretValue
from tests.modules.bitwarden.conftest import FakeSdk

MADE_UP_ID = "4e7a1c9b-2f3d-4a5e-8b6c-0d1e2f3a4b5c"


@pytest.mark.parametrize(
    ("part", "given", "named"),
    [
        ("client", "made_up_client", "client"),
        ("organization_id", "not-a-uuid", "organization's ID"),
        ("organization_id", MADE_UP_ID.upper(), "organization's ID"),
        ("organization_id", None, "organization's ID"),
        ("project_id", "not-a-uuid", "project's ID"),
        ("project_id", MADE_UP_ID.upper(), "project's ID"),
        ("project_id", None, "project's ID"),
        ("ids", [("database_password", "x")], "map"),
        ("ids", {"Database-Password": MADE_UP_ID}, "name"),
        ("ids", {"database_password": "not-a-uuid"}, "database_password"),
        ("token", "made-up-token-as-text", "access token"),
        ("api_url", "http://api.made-up.example", "API server"),
        ("api_url", "https://", "API server"),
        ("api_url", "https://api.made-up.example?q=1", "API server"),
        ("identity_url", "ftp://identity.made-up.example", "identity server"),
        ("identity_url", "https://user@identity.made-up.example", "identity server"),
        ("identity_url", "https://identity.made-up.example:notaport", "identity server"),
        ("identity_url", b"https://identity.made-up.example", "identity server"),
        ("api_url", "https://api.made-up.example\\.other.example", "API server"),
        ("api_url", " https://api.made-up.example", "API server"),
        ("api_url", "https://api.made-up.example\n", "API server"),
        ("api_url", "https://api.made-up\t.example", "API server"),
        ("api_url", "https://api_made_up.example", "API server"),
        ("api_url", "https://api.made-up.example/path#part", "API server"),
    ],
)
def test_a_bad_part_is_refused_by_naming_it(made, part, given, named):
    with pytest.raises(ValueError, match=named):
        made.store(**{part: given})


def test_a_store_with_a_path_in_its_addresses_is_built(made):
    made.store(api_url="https://vault.made-up.example/api")
    assert made.built_for == []


def test_the_sdk_is_built_for_the_two_addresses_it_was_given(made):
    made.holds("database_password")
    read(made.store(), made.client, "database_password")
    assert made.built_for == [("https://api.made-up.example", "https://identity.made-up.example")]


def test_a_held_secret_is_its_value(made):
    made.holds("database_password", "made-up-held-value")
    answer = read(made.store(), made.client, "database_password")
    assert answer == StoreAnswer(
        "database_password", Read.THE_VALUE, value=SecretValue("made-up-held-value")
    )


def test_the_store_logs_in_once_for_many_reads(made):
    made.holds("database_password")
    made.holds("api_key")
    store = made.store()
    for name in ("database_password", "api_key", "database_password"):
        assert read(store, made.client, name).answer is Read.THE_VALUE
    assert [call[0] for call in made.sdk.calls] == ["login", "get", "get", "get"]
    assert len(made.built_for) == 1


def test_a_failed_login_is_tried_again_at_the_next_read_and_not_before(made):
    made.holds("database_password")
    made.sdk.login_reply = Exception("made-up failure")
    store = made.store()
    assert read(store, made.client, "database_password").answer is Read.COULDNT_CHECK
    assert [call[0] for call in made.sdk.calls] == ["login"]
    made.sdk.login_reply = made.sdk.__class__().login_reply
    assert read(store, made.client, "database_password").answer is Read.THE_VALUE
    assert [call[0] for call in made.sdk.calls] == ["login", "login", "get"]


def test_a_read_that_fails_is_made_once(made):
    made.sdk.replies[made.ids["database_password"]] = Exception("made-up failure")
    answer = read(made.store(), made.client, "database_password")
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.reason == "Bitwarden's read raised Exception"
    assert [call[0] for call in made.sdk.calls] == ["login", "get"]


def test_an_sdk_that_cant_be_built_couldnt_check(made):
    def broken(_api, _identity):
        raise RuntimeError("made-up failure")

    answer = read(made.store(sdk=broken), made.client, "database_password")
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.reason == "the SDK couldn't be built: RuntimeError"


def test_the_map_is_copied_when_the_store_is_built(made):
    store = made.store()
    made.ids["unused_name"] = made.an_id()
    assert read(store, made.client, "unused_name").answer is Read.NOT_THERE
    assert made.sdk.calls == []


# The SDK gives every failure as a bare `Exception` with only its text, so a 429 or a 5xx can't
# be told from a session that's no good without reading that text: each drops the session.
@pytest.mark.parametrize(
    "error",
    [
        Exception("made-up failure"),
        Exception("Received error message from server: [401 Unauthorized] {}"),
        Exception("Received error message from server: [429 Too Many Requests] {}"),
        Exception("Received error message from server: [503 Service Unavailable] {}"),
    ],
)
def test_a_failed_read_drops_the_session_so_the_next_read_logs_in_again(made, error):
    made.sdk.replies[made.ids["database_password"]] = error
    store = made.store()
    assert read(store, made.client, "database_password").answer is Read.COULDNT_CHECK
    made.holds("database_password")
    assert read(store, made.client, "database_password").answer is Read.THE_VALUE
    assert [call[0] for call in made.sdk.calls] == ["login", "get", "login", "get"]


def test_bitwardens_404_keeps_the_session(made):
    store = made.store()
    assert read(store, made.client, "database_password").answer is Read.NOT_THERE
    made.holds("database_password")
    assert read(store, made.client, "database_password").answer is Read.THE_VALUE
    assert [call[0] for call in made.sdk.calls] == ["login", "get", "get"]


def test_reads_at_once_on_a_new_store_log_in_once(made):
    made.holds("database_password")
    entered = threading.Event()
    release = threading.Event()
    login = made.sdk.login

    def slow_login(*args, **kwargs):
        if not entered.is_set():
            entered.set()
            release.wait(5)
        return login(*args, **kwargs)

    made.sdk.login = slow_login
    store = made.store()
    answers = []

    def read_one():
        answers.append(read(store, made.client, "database_password"))

    first = threading.Thread(target=read_one)
    first.start()
    assert entered.wait(5)
    second = threading.Thread(target=read_one)
    second.start()
    # While the first login waits, a second read waits for it; it doesn't log in itself.
    second.join(0.5)
    assert second.is_alive()
    assert [call[0] for call in made.sdk.calls] == []
    release.set()
    first.join(5)
    second.join(5)
    assert [answer.answer for answer in answers] == [Read.THE_VALUE, Read.THE_VALUE]
    assert [call[0] for call in made.sdk.calls] == ["login", "get", "get"]
    assert len(made.built_for) == 1


def test_a_late_failure_from_an_old_session_keeps_the_new_one(made):
    first = FakeSdk(replies={made.ids["api_key"]: Exception("made-up failure")})
    second = FakeSdk()
    to_build = [first, second]
    store = made.store(sdk=lambda api_url, identity_url: to_build.pop(0))
    made.sdk = second
    made.holds("api_key")
    meanwhile = []
    get = first.get

    def late_failure(*args, **kwargs):
        if args[0] != made.ids["database_password"]:
            return get(*args, **kwargs)
        # While this read waits, another read fails with the same session and drops it, and the
        # next read logs in again.
        meanwhile.append(read(store, made.client, "api_key").answer)
        meanwhile.append(read(store, made.client, "api_key").answer)
        raise Exception("made-up late failure")

    first.get = late_failure
    assert read(store, made.client, "database_password").answer is Read.COULDNT_CHECK
    assert meanwhile == [Read.COULDNT_CHECK, Read.THE_VALUE]
    assert read(store, made.client, "api_key").answer is Read.THE_VALUE
    assert [call[0] for call in second.calls] == ["login", "get", "get"]
    assert to_build == []


def _with_project(made, project_id):
    made.holds("database_password")
    reply = made.sdk.replies[made.ids["database_password"]]
    data = dataclasses.replace(reply.data, project_id=project_id)
    made.sdk.replies[made.ids["database_password"]] = ResponseForSecretResponse(True, data)


def test_a_secret_in_the_clients_project_is_read(made):
    _with_project(made, uuid.UUID(made.project_id))
    assert read(made.store(), made.client, "database_password").answer is Read.THE_VALUE


@pytest.mark.parametrize(
    ("project", "reason"),
    [
        (lambda made: uuid.uuid4(), "Bitwarden's secret is in another project"),
        (lambda made: None, "Bitwarden's secret is in no project"),
        (lambda made: made.project_id, "Bitwarden's reply's project wasn't one project's ID"),
        (
            lambda made: [uuid.UUID(made.project_id), uuid.uuid4()],
            "Bitwarden's reply's project wasn't one project's ID",
        ),
    ],
)
def test_a_secret_outside_the_clients_project_couldnt_check_and_says_why(made, project, reason):
    _with_project(made, project(made))
    answer = read(made.store(), made.client, "database_password")
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None
    assert answer.reason == reason
