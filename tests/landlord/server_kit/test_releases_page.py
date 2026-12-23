"""The page about approved releases (`docs/operations/releases.md`) names the landlord's note where
the landlord keeps it on a server the kit makes."""

import re
from pathlib import Path

from kit_derived import landlords_environment, read_settings

from sds.landlord.release_note import RELEASE_NOTE
from tests.landlord.server_kit.conftest import EXAMPLE

PAGE = Path(__file__).parents[3] / "docs" / "operations" / "releases.md"


def test_the_pages_command_deletes_the_note_in_the_state_folder_the_kit_gives():
    state = landlords_environment(read_settings(EXAMPLE))["SDS_LANDLORD_STATE"]
    deleted = re.findall(r"^docker exec <landlord> rm (\S+)$", PAGE.read_text(), re.M)
    assert deleted == [f"{state}/{RELEASE_NOTE}"]
