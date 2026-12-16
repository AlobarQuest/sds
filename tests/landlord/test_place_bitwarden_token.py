"""The instance's Bitwarden token, placed through the place-one-secret ask (D-168) by the process
that creates the instance: at its fixed path, read-only for the process's user, only where none is
placed yet. Asked again with the same value it answers placed again; another value is the one
refusal, so no ask replaces a placed token."""

import json
import stat
import time
from concurrent.futures import ThreadPoolExecutor

from sds.identity_and_secrets.landlord_place import PLACE_PATH
from sds.instance.places import BITWARDEN_TOKEN_FILE
from tests.landlord.conftest import made_up_token
from tests.landlord.test_place_secret import app_container

TOKEN = "made-up-bitwarden-" + made_up_token()
NAME = BITWARDEN_TOKEN_FILE.name


def ask(value=TOKEN):
    return {"resource": "a-web-app", "name": NAME, "value": value}


def test_the_bitwarden_token_is_placed_at_its_fixed_path_read_only(landlord, docker):
    root = app_container(docker)
    status, body = landlord.ask(PLACE_PATH, ask())
    assert (status, json.loads(body)) == (200, {"resource": "a-web-app", "name": NAME})
    placed = root / str(BITWARDEN_TOKEN_FILE).lstrip("/")
    assert placed.read_text() == TOKEN
    assert stat.S_IMODE(placed.stat().st_mode) == 0o400
    assert TOKEN.encode() not in body


def test_the_bitwarden_token_asked_again_with_the_same_value_is_placed_again(landlord, docker):
    app_container(docker)
    first, second = landlord.ask(PLACE_PATH, ask()), landlord.ask(PLACE_PATH, ask())
    assert first == second
    assert len(docker.put) == 1


def test_a_placed_bitwarden_token_is_never_replaced(landlord, docker):
    root = app_container(docker)
    landlord.ask(PLACE_PATH, ask())
    other = "made-up-bitwarden-" + made_up_token()
    status, body = landlord.ask(PLACE_PATH, ask(other))
    assert (status, json.loads(body)) == (403, {"refused": "not_on_the_list"})
    assert (root / str(BITWARDEN_TOKEN_FILE).lstrip("/")).read_text() == TOKEN
    assert other.encode() not in body


def test_a_bitwarden_token_path_that_isnt_a_file_is_couldnt_check(landlord, docker):
    root = app_container(docker)
    (root / str(BITWARDEN_TOKEN_FILE).lstrip("/")).mkdir(parents=True)
    assert landlord.ask(PLACE_PATH, ask()) == (503, b"")
    assert docker.put == []


def test_two_tokens_placed_at_once_place_one_and_refuse_the_other(landlord, docker):
    root = app_container(docker)
    kind = docker.kind

    def slowly(name, path):
        found = kind(name, path)
        time.sleep(0.2)
        return found

    docker.kind = slowly
    values = [TOKEN, "made-up-bitwarden-" + made_up_token()]
    with ThreadPoolExecutor(2) as pool:
        statuses = list(pool.map(lambda value: landlord.ask(PLACE_PATH, ask(value))[0], values))
    assert sorted(statuses) == [200, 403]
    placed = (root / str(BITWARDEN_TOKEN_FILE).lstrip("/")).read_text()
    assert placed == values[statuses.index(200)]
    assert len(docker.put) == 1
