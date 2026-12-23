"""The landlord's list of each client's resources (D-126): its own TOML file. A list it can't read
whole is couldn't check: the server answers 503 and refuses nothing on it."""

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.landlord.clients import Client, ListError, Repository, Share, read_clients
from tests.landlord.conftest import LIST


def test_the_list_gives_each_clients_repositories_apps_and_share(tmp_path):
    path = tmp_path / "clients.toml"
    path.write_text(LIST)
    clients = read_clients(path)
    assert clients["client-a"] == Client(
        repositories={"a-web": Repository("made-up-owner/a-web", 101)},
        apps={"a-web-app": "appuuida1"},
        share=Share(cpu_millicores=4000, memory_mib=8192),
    )
    assert set(clients) == {"client-a", "client-b"}


def test_a_client_with_nothing_listed_has_nothing(tmp_path):
    path = tmp_path / "clients.toml"
    path.write_text("[clients.client-a]\n")
    assert read_clients(path)["client-a"] == Client(repositories={}, apps={}, share=None)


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
    ],
)
def test_a_list_not_of_its_shape_or_naming_a_resource_twice_is_refused_whole(tmp_path, text):
    path = tmp_path / "clients.toml"
    path.write_text(text)
    with pytest.raises(ListError):
        read_clients(path)


def test_a_missing_list_is_refused(tmp_path):
    with pytest.raises(ListError):
        read_clients(tmp_path / "missing.toml")


def test_a_list_that_cant_be_read_is_503(landlord):
    landlord.paths["clients"].write_text("not toml [")
    assert landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"}) == (503, b"")
