"""What a Dockerfile brings in beside the images it's built from, which must be pinned too
(rule 33), for the image pins check (`image_pins_check`).

- An `ADD` from an address, or from a variable that may hold one, gives the file's sha256 in
  `--checksum`.
- Anything installed comes from a lock file: `uv sync` with `--frozen` or `--locked`, or `npm ci`.
  An install by any other of the installers named here fails, and so does a download by `curl` or
  `wget`, whatever the instruction, since a `RUN`'s script can go on over lines of its own.

The list of installers is the ones this knows: another one isn't noticed.
"""

import re
from pathlib import Path
from typing import Final

ADD: Final = re.compile(r"(?:ONBUILD\s+)?ADD\s+(?P<given>.+)", re.I | re.S)
FROM_ELSEWHERE: Final = re.compile(r"[a-z][a-z0-9+.-]*://|\bgit@|\$", re.I)
CHECKSUM: Final = re.compile(r"(?:^|\s)--checksum=sha256:[0-9a-f]{64}(?=\s)")
# Between an installer and what it's told to do: its options, never another command.
_THEN: Final = r"\b[^&|;]*?[\s\"',]"
UNLOCKED: Final = re.compile(
    r"(?<![\w./-])(?:/[\w./-]*/)?(?:"
    rf"(?:apt|apt-get|aptitude|dnf|microdnf|yum|zypper|pip[\d.]*|pipx|gem|cargo|go|brew)"
    rf"{_THEN}install\b"
    rf"|apk{_THEN}add\b"
    rf"|uv{_THEN}(?:pip|tool|add|run)\b"
    rf"|(?:npm|pnpm|yarn|bun){_THEN}(?:install|i|add|update|exec)\b"
    r"|uvx\b|npx\b|bunx\b|curl\b|wget\b)"
)
SYNC: Final = re.compile(rf"(?<![\w.-])uv{_THEN}sync\b(?P<options>[^&|;]*)")
LOCKED: Final = re.compile(r"(?<!\S)[\"']?--(?:frozen|locked)\b")


def fetches(instructions: list[tuple[int, str]], name: Path) -> tuple[int, list[str]]:
    """How many of the Dockerfile `name`'s instructions, each with its line, bring something in,
    and what's wrong with each that isn't pinned."""
    count, problems = 0, []
    for number, instruction in instructions:
        added = ADD.match(instruction.strip())
        if added is not None:
            if FROM_ELSEWHERE.search(added["given"]):
                count += 1
                if CHECKSUM.search(added["given"]) is None:
                    problems.append(f"{name} line {number} adds a file with no sha256 checksum")
            continue
        synced = [found["options"] for found in SYNC.finditer(instruction)]
        unlocked = UNLOCKED.search(instruction) is not None
        if synced or unlocked:
            count += 1
        if unlocked or any(LOCKED.search(options) is None for options in synced):
            problems.append(f"{name} line {number} installs what no lock file pins")
    return count, problems
