"""A server that an earlier kit put one client on, by that kit's own timer, takes this kit with no
step by hand: by its own client's next run, or by a second client's first."""

import pytest
from kit_clients import places, settings_file
from kit_networks import BOOT_SERVICE
from kit_timer import SERVICE, earlier_settings_file

from tests.landlord.server_kit.two_clients.test_rule_15 import its_own, ran

SERVICES = "etc/systemd/system"


@pytest.fixture
def earlier(empty):
    """The first client's server, as the earlier kit left it."""
    ran(empty.first)
    root, path = empty.first.kit.root, empty.first.kit.settings.file
    places(root)["testclient"].unlink()
    service = root / SERVICES / SERVICE
    given = service.read_text()
    assert '"--all"' in given
    service.write_text(given.replace('"--all"', f'"{path}"'))
    return empty


def test_the_next_run_changes_only_the_files_place_and_the_timer(earlier):
    before = its_own(earlier.first)
    boot = earlier.first.kit.root / SERVICES / BOOT_SERVICE
    rules = boot.read_text()
    assert ran(earlier.first)[0] == ["settings file's place", "put-back timer"]
    after = its_own(earlier.first)
    assert after["kept"].pop("settings-file") and after == before
    assert boot.read_text() == rules
    assert ran(earlier.first) == ([], [])


def test_a_second_clients_run_finds_the_firsts_file_and_keeps_its_place(earlier):
    ran(earlier.second)
    root = earlier.first.kit.root
    assert settings_file(places(root)["testclient"]) == earlier.first.kit.settings.file
    assert [ran(world) for world in earlier] == [([], []), ([], [])]
    code, lines, _ = earlier.first.passes("--all")
    assert code == 0 and len(lines) == 2


def test_the_earlier_timers_pass_still_serves_its_client_until_then(earlier):
    new = earlier.first.redeploy("testclient-instance")
    code, line, _ = earlier.first.put_back(str(earlier_settings_file(earlier.first.kit.root)))
    assert (code, line["client"]) == (0, "testclient") and new.running


def test_a_path_systemd_would_read_another_way_is_read_back_whole(tmp_path):
    service = tmp_path / SERVICES / SERVICE
    assert earlier_settings_file(tmp_path) is None
    service.parent.mkdir(parents=True)
    start = 'ExecStart="/repo/.venv/bin/python" "/repo/deploy/server/put_back.py"'
    service.write_text(f'{start} "/made up/100%%/a$$b\\"c\\\\d.toml"\n')
    assert str(earlier_settings_file(tmp_path)) == '/made up/100%/a$b"c\\d.toml'
    service.write_text(f'{start} "--all"\n')
    assert earlier_settings_file(tmp_path) is None
