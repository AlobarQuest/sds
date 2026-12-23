"""Rule 30, the creates' part: Coolify's reply to a create is checked before its uuid is used. A
status other than the one the create expects, or a body that doesn't give one uuid of Coolify's
shape, is `VendorFailed`, which the ask answers as couldn't check, never created; and the reason
never holds Coolify's text."""

import pytest

from sds.identity_and_secrets.outbound import NoAnswer, Reply
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import FakeSender, json_reply
from tests.landlord.creates.conftest import ASKS, POSTGRES_IMAGE
from tests.landlord.creates.test_coolify_creates import NEW
from tests.landlord.test_coolify import coolify

MARKER = "zz-coolify-marker"


@pytest.mark.parametrize(
    "reply",
    [
        json_reply(422, {"message": MARKER}),
        json_reply(500, {"uuid": "madeapp1"}),
        json_reply(200, {"uuid": "madeapp1"}),
        json_reply(201, {"message": MARKER}),
        json_reply(201, {"uuid": "Not A Uuid " + MARKER}),
        json_reply(201, {"uuid": 7}),
        json_reply(201, [{"uuid": "madeapp1"}]),
        Reply(201, b"not json " + MARKER.encode()),
        NoAnswer(MARKER),
    ],
)
def test_rule_30_a_create_reply_not_of_coolifys_contract_fails(reply):
    with pytest.raises(VendorFailed) as failed:
        coolify(FakeSender(reply)).create_app(
            NEW, "githubappone", "owner/a-web", "main", 3000, ("web-a.example.test",), ()
        )
    assert MARKER not in str(failed.value)


def test_rule_30_a_database_reply_is_checked_as_an_apps_is():
    with pytest.raises(VendorFailed):
        coolify(FakeSender(json_reply(201, {}))).create_database(NEW, POSTGRES_IMAGE)


def test_rule_30_a_vendor_that_fails_is_couldnt_check_never_created(creating):
    creating.hosting.failing_creates = True
    for path, body in ASKS.values():
        assert creating.ask(path, body()) == (503, b"")


@pytest.mark.parametrize(
    "held",
    [{}, {"settings": None}, {"settings": {}}, {"settings": {"is_auto_deploy_enabled": "false"}}],
)
def test_rule_30_an_app_that_doesnt_say_whether_a_push_deploys_it_fails(held):
    with pytest.raises(VendorFailed):
        coolify(FakeSender(json_reply(200, {"uuid": "madeapp1"} | held))).deploys_on_a_push(
            "madeapp1"
        )


@pytest.mark.parametrize("push_deploys", [True, None])
def test_rule_30_an_app_a_push_may_deploy_is_couldnt_check_until_coolify_says_it_doesnt(
    creating, push_deploys
):
    path, body = ASKS["app"]
    creating.hosting.push_deploys = push_deploys
    for _ in range(2):
        assert creating.ask(path, body()) == (503, b"")
    creating.hosting.push_deploys = False
    assert creating.ask(path, body())[0] == 200
    assert len(creating.hosting.created) == 1
