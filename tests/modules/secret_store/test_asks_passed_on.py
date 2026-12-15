"""What the secret store station asks the landlord for another part, with no module call: a GitHub
token for the GitHub and toolchain modules, a launch's files read out for the GitHub module, and a
secret value placed in a container. Each part gets back only the answer, never the caller."""

import pytest

from sds.identity_and_secrets.landlord import GitHubToken
from sds.identity_and_secrets.landlord_place import Place
from sds.identity_and_secrets.landlord_replies import RESOURCE
from sds.identity_and_secrets.landlord_set import NAME_KEY, VALUE_KEY
from sds.identity_and_secrets.values import SecretValue
from sds.modules.github.repository_token import GitHubTokens
from sds.modules.github.round_write import ReadOutFiles
from sds.modules.secret_store.station import SecretStoreStation
from tests.identity_and_secrets.landlord.conftest import EXPECTED, NOW, RESOURCE_NAME
from tests.modules.secret_store.conftest import ACTOR, secret_store_call

SECRET_NAME = "change-manager-credential"
VALUE = "-".join(("made", "up", "station", "secret", "p3"))


def test_a_github_token_is_asked_of_the_landlord_and_only_its_answer_given(station, landlord):
    answer = station.github_token(RESOURCE_NAME, EXPECTED, NOW)
    assert answer.answer is GitHubToken.A_TOKEN
    assert len(landlord.sent) == 1


def test_the_station_meets_what_a_repositorys_token_and_a_rounds_write_ask_of_it(station):
    assert isinstance(station, GitHubTokens)
    read_out: ReadOutFiles = station.read_out
    assert callable(read_out)


def test_a_secret_is_placed_in_the_container_the_landlord_names(station, landlord):
    answer = station.place_secret(RESOURCE_NAME, SECRET_NAME, SecretValue(VALUE))
    assert answer.answer is Place.PLACED
    [sent] = landlord.sent
    assert sent.json == {RESOURCE: RESOURCE_NAME, NAME_KEY: SECRET_NAME, VALUE_KEY: VALUE}


def test_a_place_has_no_module_call_so_its_value_never_reaches_the_record(station, landlord):
    ask = f'{{"{RESOURCE}": "{RESOURCE_NAME}", "{NAME_KEY}": "{SECRET_NAME}", "{VALUE_KEY}": "x"}}'
    with pytest.raises(ValueError):
        station.call(secret_store_call(ask))
    assert landlord.sent == []


def test_a_landlord_caller_without_the_place_ask_is_refused_at_construction(caller):
    class WithoutPlace:
        def __getattr__(self, name):
            if name == "place_secret":
                raise AttributeError(name)
            return getattr(caller, name)

    with pytest.raises(ValueError):
        SecretStoreStation(ACTOR, WithoutPlace(), clock=lambda: NOW)
