"""Rule 25: a module acts only on what its piece of work names. The onboarding command asks the
landlord to create only the Change Manager the instance's settings name and the app and databases
the footprint file's `[creates]` names, on the client's networks the file gives."""

from tests.members_and_directives.onboarding.conftest import (
    APP,
    CHANGE_MANAGER,
    DATABASE,
    answer,
)


def test_rule_25_onboarding_asks_to_create_only_what_its_file_and_settings_name(
    run, record, landlord
):
    run()
    answer(record)
    run()
    asked = {(kind, ask.resource, ask.network) for kind, ask in landlord.asked}
    assert asked == {
        ("change manager", CHANGE_MANAGER, "instance-net"),
        ("database", DATABASE, "apps-net"),
        ("app", APP, "apps-net"),
    }
