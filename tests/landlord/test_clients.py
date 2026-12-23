"""The landlord's list of each client's resources (D-126): its own TOML file. A list it can't read
whole is couldn't check: the server answers 503 and refuses nothing on it."""

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.landlord.client_list import good_clients
from sds.landlord.clients import (
    Client,
    ListError,
    PublicNames,
    Record,
    Repository,
    Share,
    clients_from,
)
from tests.landlord.conftest import LIST, record_table


def test_the_list_gives_each_clients_repositories_apps_and_share():
    clients = clients_from(LIST.encode())
    assert clients["client-a"] == Client(
        repositories={"a-web": Repository("made-up-owner/a-web", 101)},
        apps={"a-web-app": "appuuida1"},
        share=Share(cpu_millicores=4000, memory_mib=8192),
        public_names=PublicNames(("change-manager-a.example.test",), ("web-a.example.test",)),
    )
    assert set(clients) == {"client-a", "client-b"}


def test_a_client_with_nothing_listed_has_nothing():
    assert clients_from(b"[clients.client-a]\n")["client-a"] == Client(
        repositories={}, apps={}, share=None
    )


def test_the_list_gives_a_clients_record_apart_from_its_databases():
    clients = clients_from((LIST + record_table()).encode())
    assert clients["client-a"].record == Record(
        "client-a-record", "recorduuida1", "sds_record", "sds_running"
    )
    assert clients["client-a"].databases == {}
    assert clients["client-b"].record is None


@pytest.mark.parametrize(
    "text",
    [
        "not toml [",
        "clients = 7\n",
        "[other]\n",
        "[clients.Client-A]\n",
        "[clients.client-a]\nextra = 1\n",
        "[clients.client-a.apps]\nAPP = 'appuuida1'\n",
        "[clients.client-a.apps]\napp = 7\n",
        "[clients.client-a.apps]\napp = 'Has Space'\n",
        "[clients.client-a.repositories.web]\nrepository = 'no-owner'\ninstallation = 1\n",
        "[clients.client-a.repositories.web]\nrepository = 'o/n'\ninstallation = '1'\n",
        "[clients.client-a.repositories.web]\nrepository = 'o/n'\ninstallation = 0\n",
        "[clients.client-a.repositories.web]\nrepository = 'o/n'\n",
        "[clients.client-a.repositories.web]\nrepository = 'o/n'\ninstallation = 1\nx = 1\n",
        "[clients.client-a.apps]\nweb = 'appuuida1'\n[clients.client-b.apps]\nweb = 'appuuidb1'\n",
        "[clients.client-a.apps]\nweb = 'appuuida1'\n"
        "[clients.client-a.repositories.web]\nrepository = 'o/n'\ninstallation = 1\n",
        "[clients.client-a.share]\ncpu_millicores = 1000\n",
        "[clients.client-a.share]\ncpu_millicores = 0\nmemory_mib = 1\n",
        "[clients.client-a.share]\ncpu_millicores = '1'\nmemory_mib = 1\n",
        "[clients.client-a.standing]\nlandlord = 7\n",
        "[clients.client-a.standing.landlord]\ncpu_millicores = 100\n",
        "[clients.client-a.standing.landlord]\ncpu_millicores = 100\nmemory_mib = 0\n",
        "[clients.client-a.standing.The_Landlord]\ncpu_millicores = 100\nmemory_mib = 1\n",
        "[clients.client-a.public_names]\nchange_manager = []\n",
        "[clients.client-a.public_names]\nchange_manager = ['']\napps = []\n",
        "[clients.client-a.public_names]\nchange_manager = ['*.example.test']\napps = []\n",
        "[clients.client-a.public_names]\nchange_manager = ['client-a-instance']\napps = []\n",
        "[clients.client-a.public_names]\nchange_manager = []\napps = []\ninstance = []\n",
        "[clients.client-a.public_names]\nchange_manager = ['a.test']\napps = ['a.test']\n",
        "[clients.client-a.public_names]\nchange_manager = []\napps = ['a.test', 'a.test']\n",
    ],
)
def test_a_list_not_of_its_shape_or_naming_a_resource_twice_is_refused_whole(text):
    with pytest.raises(ListError):
        good_clients(text.encode(), {}, ())


def test_every_problem_is_named_by_its_key_at_once_and_no_value_is_repeated():
    given = b"""
[clients.client-a]
repositores = {}
[clients.client-a.share]
cpu_millicores = "Zz-Marker"
[clients.client-b.repositories.b-web]
repository = "Zz-Marker"
installation = 1
[clients.client-b.public_names]
change_manager = ["Zz-Marker.example.test"]
"""
    with pytest.raises(ListError) as refused:
        clients_from(given)
    assert refused.value.problems == (
        "clients.client-a.repositores: nothing declares it",
        "clients.client-a.share.memory_mib: it's missing",
        "clients.client-a.share.cpu_millicores: it isn't a positive whole number",
        "clients.client-b.repositories.b-web.repository: it isn't owner/name",
        "clients.client-b.public_names.apps: it's missing",
        "clients.client-b.public_names.change_manager: it isn't a list of public hosts",
    )


def test_a_first_list_that_cant_be_read_is_503(landlord):
    landlord.paths["clients"].write_text("not toml [")
    assert landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"}) == (503, b"")
