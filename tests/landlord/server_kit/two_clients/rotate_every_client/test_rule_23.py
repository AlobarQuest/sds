"""Rule 23, for the rotation of every client's secrets: no line, and no command it runs, holds a
secret's value or a secret's ID."""

from sds.identity_and_secrets.inventory import RECORD_PASSWORD
from tests.identity_and_secrets.rotation.conftest import OLD, SECRET
from tests.landlord.server_kit.two_clients.conftest import FIRST, SECOND


def test_rule_23_no_line_or_command_holds_a_value_or_a_secrets_id(every):
    ids, sleep = set(), every.clock.sleep

    def sleeps(seconds):
        ids.update(*(every[name].flow.world.vault.temporaries for name in (SECOND, FIRST)))
        sleep(seconds)

    every.clock.sleep = sleeps
    assert every.run()[0] == 0

    worlds = [every[name].flow.world for name in (SECOND, FIRST)]
    values = [OLD, *(world.old_password for world in worlds)]
    values += [world.vault.main[name] for world in worlds for name in (SECRET, RECORD_PASSWORD)]
    given = [part for name in (SECOND, FIRST) for asked in every[name].asked for part in asked]
    assert ids
    for each in (*ids, *(value.reveal() for value in values)):
        assert each not in every.said and not any(each in part for part in given)
