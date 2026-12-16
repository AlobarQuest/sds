"""The dev kit's scripts (`deploy/dev/`), run for real against fakes of `iptables` and `docker` on
their PATH: no test reaches a firewall, Docker, or a network. Each fake writes every call it gets to
`calls`, one line each, and keeps what it made in its own folder."""

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

KIT = Path(__file__).parents[3] / "deploy" / "dev"

FAKE_IPTABLES = r"""#!/bin/bash
echo "iptables $*" >> "$FAKE/calls"
case "$*" in
  *" -C "*)
    if [ -n "$CHECK_EXIT" ]; then exit "$CHECK_EXIT"; fi
    [ -f "$FAKE/rule" ] && exit 0
    exit 1 ;;
  *" -I "*)
    if [ -n "$INSERT_EXIT" ]; then exit "$INSERT_EXIT"; fi
    echo "$*" > "$FAKE/inserted"
    [ -n "$INSERT_DOES_NOTHING" ] || touch "$FAKE/rule"
    exit 0 ;;
esac
exit 2
"""

# Networks are files in $FAKE/networks holding their subnet; a joined container is a line in
# $FAKE/joined/<network>.
FAKE_DOCKER = r"""#!/bin/bash
echo "docker $*" >> "$FAKE/calls"
if [ -n "$DOCKER_EXIT" ]; then exit "$DOCKER_EXIT"; fi
mkdir -p "$FAKE/networks" "$FAKE/joined"
name="${!#}"
case "$1 $2" in
  "network ls")
    wanted="${4#name=^}"; wanted="${wanted%\$}"
    [ -f "$FAKE/networks/$wanted" ] && echo "$wanted"
    exit 0 ;;
  "network inspect")
    case "$*" in
      *IPAM*) cat "$FAKE/networks/$name" ;;
      *Containers*) cat "$FAKE/joined/$name" 2>/dev/null ;;
    esac
    exit 0 ;;
  "network create")
    subnet=""; previous=""
    for each in "$@"; do
      [ "$previous" = "--subnet" ] && subnet="$each"
      previous="$each"
    done
    echo "$subnet " > "$FAKE/networks/$name"
    exit 0 ;;
  "network connect")
    echo "$4 " >> "$FAKE/joined/$3"
    exit 0 ;;
esac
exit 2
"""


@dataclass
class Ran:
    code: int
    lines: list[dict]
    calls: list[str]
    stderr: str


@dataclass
class Fakes:
    folder: Path

    def run(self, script: str, *arguments: str, **environment: str) -> Ran:
        done = subprocess.run(
            ["/bin/bash", str(KIT / script), *arguments],
            capture_output=True,
            text=True,
            env={"PATH": f"{self.folder / 'bin'}:/usr/bin:/bin", "FAKE": str(self.folder)}
            | environment,
            timeout=30,
        )
        calls = self.folder / "calls"
        return Ran(
            done.returncode,
            [json.loads(line) for line in done.stdout.splitlines()],
            calls.read_text().splitlines() if calls.exists() else [],
            done.stderr,
        )

    def network(self, name: str, subnet: str, *joined: str) -> None:
        (self.folder / "networks").mkdir(exist_ok=True)
        (self.folder / "joined").mkdir(exist_ok=True)
        (self.folder / "networks" / name).write_text(f"{subnet} \n")
        (self.folder / "joined" / name).write_text("".join(f"{each} " for each in joined))


@pytest.fixture
def fakes(tmp_path):
    folder = tmp_path / "fake"
    (folder / "bin").mkdir(parents=True)
    for name, text in (("iptables", FAKE_IPTABLES), ("docker", FAKE_DOCKER)):
        (folder / "bin" / name).write_text(text)
        (folder / "bin" / name).chmod(0o755)
    return Fakes(folder)
