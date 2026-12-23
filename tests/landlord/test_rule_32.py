"""Rule 32, the landlord's list and its launch images: a list that can't be read whole and good
refuses, and never widens what a client may do. The last good list of clients stays in use while the
one in place is bad, across a restart too, and with none ever read every ask is couldn't check."""

import json

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.landlord import client_list
from sds.landlord.client_list import ClientList
from sds.landlord.settings import SettingError, settings_from
from tests.landlord.conftest import LIST, PINNED_IMAGE, SERVED_HERE, log_lines
from tests.landlord.test_settings import GOOD

ASK = {"resource": "a-web"}
# One client's app given to the other, a key misspelled, and a file cut short.
BAD = {
    "another client's app": LIST.replace("appuuidb1", "appuuida1"),
    "a misspelled key": LIST.replace("[clients.client-b.apps]", "[clients.client-b.aps]"),
    "cut short": LIST[: LIST.index('b-web"')],
}


@pytest.mark.parametrize("bad", BAD.values(), ids=BAD)
def test_rule_32_a_bad_list_is_never_used_and_the_last_good_one_stays(landlord, bad):
    assert landlord.ask(GITHUB_TOKEN_PATH, ASK)[0] == 200
    landlord.paths["clients"].write_text(bad)
    assert landlord.ask(GITHUB_TOKEN_PATH, ASK)[0] == 200
    assert landlord.ask(GITHUB_TOKEN_PATH, {"resource": "b-web"}, client="client-b")[0] == 200


def test_rule_32_with_no_good_list_ever_read_every_ask_is_couldnt_check(landlord):
    landlord.paths["clients"].write_text(BAD["a misspelled key"])
    assert landlord.ask(GITHUB_TOKEN_PATH, ASK) == (503, b"")
    landlord.paths["clients"].unlink()
    assert landlord.ask(GITHUB_TOKEN_PATH, ASK) == (503, b"")
    assert landlord.tokens.asked == []


def test_rule_32_a_restart_beside_a_bad_list_still_has_the_last_good_one(landlord):
    path, journal = landlord.paths["clients"], landlord.launches.journal
    good = ClientList(path, path.parent / "state", journal, SERVED_HERE).read()
    path.write_text(BAD["another client's app"])
    assert ClientList(path, path.parent / "state", journal, SERVED_HERE).read() == good


def test_rule_32_a_good_list_that_cant_be_kept_never_brings_the_older_one_back(
    landlord, monkeypatch
):
    assert landlord.ask(GITHUB_TOKEN_PATH, ASK)[0] == 200

    def full(path, data):
        raise OSError("made up")

    monkeypatch.setattr(client_list, "replace_file", full)
    landlord.paths["clients"].write_text(LIST.replace("a-web]", "a-renamed]"))
    # The new list takes `a-web` away, and the older one, still kept, gives it.
    assert landlord.ask(GITHUB_TOKEN_PATH, ASK) == (503, b"")
    assert _list_answer(landlord) == "couldn't check"


def test_rule_32_the_log_says_once_whats_wrong_and_readiness_says_it_until_its_mended(
    landlord, capfd
):
    assert landlord.ask(GITHUB_TOKEN_PATH, ASK)[0] == 200
    landlord.paths["clients"].write_text(BAD["another client's app"])
    capfd.readouterr()
    for _ in range(2):
        landlord.ask(GITHUB_TOKEN_PATH, ASK)
    said = [line for line in log_lines(capfd.readouterr()) if "problems" in line]
    problem = "clients.client-b.apps.b-web-app: it's the same app or database as"
    assert [line["problems"] for line in said] == [[f"{problem} clients.client-a.apps.a-web-app"]]
    assert _list_answer(landlord) == "failed"
    landlord.paths["clients"].write_text(LIST)
    assert _list_answer(landlord) == "passed"


def _list_answer(landlord):
    status, body = landlord.ask("/health/ready", None, method="GET", credential="")
    # The firewall's probe hasn't run here, so it isn't ready either way.
    assert status == 503
    return json.loads(body)["list"]


@pytest.mark.parametrize("ask_between", [True, False])
def test_rule_32_a_client_a_change_removed_never_comes_back_by_a_bad_edit_after_it(
    landlord, ask_between
):
    path, journal = landlord.paths["clients"], landlord.launches.journal
    ask = {"resource": "b-web"}
    assert landlord.ask(GITHUB_TOKEN_PATH, ask, client="client-b")[0] == 200
    without_b = LIST[: LIST.index("[clients.client-b.repositories")].encode()
    # As the command does it: another process, with a list of its own.
    ClientList(path, path.parent / "state", journal, SERVED_HERE).change(without_b)
    if ask_between:
        assert landlord.ask(GITHUB_TOKEN_PATH, ask, client="client-b")[0] == 403
    path.write_text("not toml [")
    assert landlord.ask(GITHUB_TOKEN_PATH, ask, client="client-b")[0] == 403
    assert landlord.ask(GITHUB_TOKEN_PATH, ASK)[0] == 200


def test_rule_32_a_change_that_wasnt_put_in_place_is_never_the_list_in_use(landlord):
    path, journal = landlord.paths["clients"], landlord.launches.journal
    without_b = LIST[: LIST.index("[clients.client-b.repositories")].encode()
    assert landlord.ask(GITHUB_TOKEN_PATH, ASK)[0] == 200
    elsewhere = path.parent / "no-such-folder" / path.name
    with pytest.raises(OSError):
        ClientList(elsewhere, path.parent / "state", journal, SERVED_HERE).change(without_b)
    path.write_text("not toml [")
    ask = {"resource": "b-web"}
    assert landlord.ask(GITHUB_TOKEN_PATH, ask, client="client-b")[0] == 200


@pytest.mark.parametrize(
    "given",
    [
        None,
        "",
        "[]",
        PINNED_IMAGE,
        f'["{PINNED_IMAGE}", "registry.example.test/made-up/toolchain:22"]',
        '["registry.example.test/made-up/toolchain"]',
        f'["{PINNED_IMAGE}", 1]',
    ],
)
def test_rule_32_a_list_of_launch_images_that_cant_be_read_refuses_the_start(given):
    name = "SDS_LANDLORD_LAUNCH_IMAGES"
    environment = {key: value for key, value in GOOD.items() if key != name}
    if given is not None:
        environment[name] = given
    with pytest.raises(SettingError) as refused:
        settings_from(environment)
    assert refused.value.settings == (name,)
