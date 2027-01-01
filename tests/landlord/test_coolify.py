"""The Coolify adapter: a deploy pins the application to the commit and starts it, and a set
creates or updates one variable. Its sender is a fake, so nothing reaches Coolify."""

import json

import pytest

from sds.landlord.coolify import Coolify
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import COMMIT, FakeSender, Placed, json_reply, outbound

HOST = "coolify.example.test"
TOKEN = "made-up-coolify-token"
PINNED = json_reply(200, {"uuid": "appuuida1"})
STARTED = json_reply(
    200,
    {
        "deployments": [
            {"message": "queued", "resource_uuid": "appuuida1", "deployment_uuid": "made-up-1"}
        ]
    },
)
SET = json_reply(201, [{"uuid": "made-up-env", "key": "MADE_UP", "value": "v"}])


def coolify(sender, token: str | None = TOKEN):
    return Coolify(HOST, Placed(token), outbound(sender))


def test_a_deploy_pins_the_application_to_the_commit_and_then_starts_it():
    sender = FakeSender(PINNED, STARTED)
    coolify(sender).deploy("appuuida1", COMMIT)
    pin, start = sender.sent
    assert (pin.method, pin.url) == ("PATCH", f"https://{HOST}/api/v1/applications/appuuida1")
    assert json.loads(pin.body) == {"git_commit_sha": COMMIT}
    assert (start.method, start.url) == ("POST", f"https://{HOST}/api/v1/deploy?uuid=appuuida1")
    assert {pin.headers["Authorization"], start.headers["Authorization"]} == {f"Bearer {TOKEN}"}


def test_a_set_creates_or_updates_the_one_variable():
    sender = FakeSender(SET)
    coolify(sender).set_variable("appuuida1", "MADE_UP", "v")
    [sent] = sender.sent
    assert (sent.method, sent.url) == (
        "PATCH",
        f"https://{HOST}/api/v1/applications/appuuida1/envs/bulk",
    )
    assert json.loads(sent.body) == {"data": [{"key": "MADE_UP", "value": "v"}]}


@pytest.mark.parametrize("ask", ["deploy", "set"])
def test_a_token_not_placed_does_nothing_and_sends_nothing(ask):
    sender = FakeSender()
    with pytest.raises(VendorFailed):
        if ask == "deploy":
            coolify(sender, token=None).deploy("appuuida1", COMMIT)
        else:
            coolify(sender, token=None).set_variable("appuuida1", "MADE_UP", "v")
    assert sender.sent == []


def test_a_pin_that_fails_starts_no_deploy():
    sender = FakeSender(json_reply(404, {"message": "Resource not found."}))
    with pytest.raises(VendorFailed):
        coolify(sender).deploy("appuuida1", COMMIT)
    assert len(sender.sent) == 1


def test_two_deploys_of_one_application_never_interleave_their_pin_and_start():
    import threading
    import time

    class SlowPin(FakeSender):
        def __call__(self, method, url, headers, body, timeout, largest_body=None):
            reply = super().__call__(method, url, headers, body, timeout)
            if method == "PATCH":
                time.sleep(0.1)
            return reply

    sender = SlowPin(PINNED, STARTED, PINNED, STARTED)
    adapter = coolify(sender)
    other = "fedcba9876543210fedcba9876543210fedcba98"
    asks = [threading.Thread(target=adapter.deploy, args=("appuuida1", c)) for c in (COMMIT, other)]
    for ask in asks:
        ask.start()
    for ask in asks:
        ask.join(timeout=10)
    assert [sent.method for sent in sender.sent] == ["PATCH", "POST", "PATCH", "POST"]


def test_an_image_is_named_by_its_commit_which_the_app_is_told_too():
    sender = FakeSender(PINNED)
    coolify(sender).name_image("appuuida1", COMMIT)
    [sent] = sender.sent
    assert (sent.method, sent.url) == ("PATCH", f"https://{HOST}/api/v1/applications/appuuida1")
    assert json.loads(sent.body) == {
        "docker_registry_image_tag": COMMIT,
        "git_commit_sha": COMMIT,
    }


@pytest.mark.parametrize("reply", [json_reply(200, {"uuid": "another"}), json_reply(422, {})])
def test_an_image_coolify_doesnt_say_it_named_is_couldnt_check(reply):
    with pytest.raises(VendorFailed):
        coolify(FakeSender(reply)).name_image("appuuida1", COMMIT)


def test_a_start_is_a_post_alone_and_pins_nothing():
    sender = FakeSender(STARTED)
    coolify(sender).start("appuuida1")
    [sent] = sender.sent
    assert (sent.method, sent.url) == ("POST", f"https://{HOST}/api/v1/deploy?uuid=appuuida1")


RUNS_AN_IMAGE = {
    "build_pack": "dockerimage",
    "docker_registry_image_name": "images.invalid/app-made-up",
    "docker_registry_image_tag": COMMIT,
}


def test_the_image_an_application_names_is_read():
    sender = FakeSender(json_reply(200, RUNS_AN_IMAGE))
    assert coolify(sender).app_image("appuuida1") == f"images.invalid/app-made-up:{COMMIT}"


@pytest.mark.parametrize(
    "changed", [{"build_pack": "dockerfile"}, {"docker_registry_image_tag": None}]
)
def test_an_application_that_names_no_image_is_couldnt_check(changed):
    with pytest.raises(VendorFailed):
        coolify(FakeSender(json_reply(200, RUNS_AN_IMAGE | changed))).app_image("appuuida1")
