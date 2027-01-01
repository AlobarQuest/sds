"""The create asks' callers: each sends its ask's body to its own path, with the landlord
credential, and reads the landlord's reply into created, refused, or couldn't check."""

import pytest

from sds.identity_and_secrets.landlord_create_reply import Create, CreateAnswer
from sds.identity_and_secrets.landlord_replies import Refusal
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, HOST, reply
from tests.identity_and_secrets.landlord.create.conftest import KINDS, app_ask, change_manager_ask


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_a_create_sends_its_ask_to_its_own_path_and_reads_created(creates, landlord, kind):
    path, made, method = KINDS[kind]
    asked = made()
    landlord.answer(reply(200, {"resource": asked.resource}))
    assert method(creates, asked) == CreateAnswer(Create.CREATED, resource=asked.resource)
    [sent] = landlord.sent
    assert (sent.method, sent.host, sent.path) == ("POST", HOST, path)
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"
    assert sent.json == asked.body()


def test_an_apps_body_holds_each_value_under_the_contracts_keys():
    assert app_ask().body() == {
        "resource": "a-new-app",
        "repository": "a-web",
        "branch": "main",
        "network": "client-a-apps",
        "port": 3000,
        "cpu_millicores": 500,
        "memory_mib": 256,
        "domains": ["web-a.example.test"],
    }


@pytest.mark.parametrize("refusal", [Refusal.NOT_ON_THE_LIST, Refusal.OVER_SHARE])
@pytest.mark.parametrize("kind", sorted(KINDS))
def test_each_of_the_landlords_refusals_is_refused(creates, landlord, kind, refusal):
    _, made, method = KINDS[kind]
    landlord.answer(reply(403, {"refused": refusal.value}))
    assert method(creates, made()) == CreateAnswer(Create.REFUSED, refusal=refusal)


@pytest.mark.parametrize("field", ["resource", "network", "repository"])
def test_a_name_not_of_the_shape_is_refused_before_anything_is_sent(creates, landlord, field):
    answer = creates.create_app(app_ask(**{field: "Not A Name"}))
    assert answer == CreateAnswer(Create.REFUSED, refusal=Refusal.NOT_A_NAME)
    assert landlord.sent == []


def test_a_name_not_of_the_shape_is_refused_before_the_credential_is_read(creates, placed):
    creates.create_app(app_ask(resource="Not A Name"))
    assert placed.reads == 0


@pytest.mark.parametrize(
    "changed",
    [
        {"port": 0},
        {"port": 65536},
        {"port": True},
        {"cpu_millicores": 0},
        {"memory_mib": "256"},
        {"branch": "-main"},
        {"branch": "a..b"},
        {"branch": ""},
        {"domains": ()},
        {"domains": ("http://web-a.example.test",)},
        {"domains": ("https://web-a.example.test",)},
        {"domains": ("web-a.example.test", "web-a.example.test")},
        {"domains": "web-a.example.test"},
    ],
)
def test_a_value_not_of_the_contracts_shape_raises_before_anything_is_sent(landlord, changed):
    with pytest.raises(ValueError):
        app_ask(**changed)
    assert landlord.sent == []


@pytest.mark.parametrize("domains", [(), ("http://change-manager-a.example.test",)])
def test_a_change_managers_domains_are_checked_as_an_apps_are(landlord, domains):
    with pytest.raises(ValueError):
        change_manager_ask(domains=domains)
    assert landlord.sent == []


def test_a_credential_that_cant_be_read_is_couldnt_check_and_sends_nothing(
    creates, landlord, placed
):
    placed.answer = "nothing is placed"
    answer = creates.create_app(app_ask())
    assert answer.answer is Create.COULDNT_CHECK
    assert landlord.sent == []


def test_an_answer_is_compared_with_is_never_read_as_true(creates, landlord):
    landlord.answer(reply(200, {"resource": "a-new-app"}))
    answer = creates.create_app(app_ask())
    with pytest.raises(TypeError):
        bool(answer)
    with pytest.raises(TypeError):
        bool(answer.answer)
