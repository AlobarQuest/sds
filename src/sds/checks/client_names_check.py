"""Check that no code names a client (rule 14).

Instances differ only in settings and secrets, so a client's name in the code, an image, or a deploy
kit is a change made for one client. The names are the ones on `LIST`, which says why a real
client's never goes there. A name is found in a file's text and in its path, in any case and inside
a longer word, and a finding never says more than the file and the line.

The list holds every name, and the example of a server's settings names a made-up client, as each
server's own settings file does. Nothing else is left out.

It's couldn't check when the list can't be read or names no client, when a folder it reads holds no
file, or when a file can't be read as text.
"""

import tomllib
from pathlib import Path
from typing import Final

from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.tree import files_in, text_of

LIST: Final = Path("src/sds/checks/client_names.toml")
SETTINGS: Final = Path("deploy/server/server.example.toml")
FOLDERS: Final = ("src", "images", "deploy")
FIX: Final = "a client's need is a setting, or a module that every instance has"


def check_client_names(root: Path) -> Found:
    names = _names(root)
    files = [path for path in files_in(root) if path.parts[0] in FOLDERS]
    missing = set(FOLDERS) - {path.parts[0] for path in files}
    unchecked = [f"there's no file in {folder}/" for folder in sorted(missing)]
    problems: list[str] = []
    looked = [path for path in files if path not in (LIST, SETTINGS)]
    for path in looked:
        if _holds(path.as_posix(), names):
            problems.append(f"the name {path} names a client; {FIX}")
        try:
            lines = text_of(root, path).splitlines()
        except CouldntCheckError as error:
            # Not swallowed: the check's answer is couldn't check, with this reason.
            unchecked.append(str(error))
            continue
        problems += [
            f"{path}:{number} names a client; {FIX}"
            for number, line in enumerate(lines, start=1)
            if _holds(line, names)
        ]
    return Found(len(looked), "files", tuple(problems), tuple(unchecked))


def _holds(text: str, names: tuple[str, ...]) -> bool:
    folded = text.casefold()
    return any(name in folded for name in names)


def _names(root: Path) -> tuple[str, ...]:
    """Each name on the list, in one case."""
    try:
        listed = tomllib.loads(text_of(root, LIST))
    except tomllib.TOMLDecodeError as error:
        raise CouldntCheckError(f"{LIST} isn't valid TOML: {error}") from error
    names = listed.get("names")
    if set(listed) != {"names"} or not isinstance(names, list) or not names:
        raise CouldntCheckError(f"{LIST} has to hold one list, `names`, with a name in it")
    if not all(isinstance(name, str) and name.strip() for name in names):
        raise CouldntCheckError(f"{LIST} holds a name that's empty or isn't text")
    return tuple(name.strip().casefold() for name in names)
