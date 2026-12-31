"""Where each client's settings file is, kept on the server in that client's own folder. So a run
for one client can read the others', and a put-back pass serves every one (`put_back.py --all`)."""

import os
from pathlib import Path
from typing import Final

from kit_derived import SETTINGS_FOLDER
from kit_settings import KitSettings

from sds.landlord.replace_file import replace_file

SETTINGS_PLACE: Final = "settings-file"


def places(root: Path) -> dict[str, Path]:
    """Each client's file that says where its settings file is, by the client's name."""
    found = sorted((root / SETTINGS_FOLDER).glob(f"*/{SETTINGS_PLACE}"))
    return {each.parent.name: each for each in found}


def settings_file(place: Path) -> Path:
    return Path(os.fsdecode(place.read_bytes()))


def keep_place(root: Path, settings: KitSettings) -> bool:
    """Keeps where the client's settings file is, unless that's kept already; whether it did."""
    place = root / SETTINGS_FOLDER / settings.name / SETTINGS_PLACE
    if place.is_file() and settings_file(place) == settings.file:
        return False
    place.parent.mkdir(parents=True, exist_ok=True)
    replace_file(place, os.fsencode(settings.file))
    return True
