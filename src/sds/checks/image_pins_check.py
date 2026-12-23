"""Check that every image that's built from, run, or deployed, everything an image's build brings
in, and every action a workflow uses, is pinned (rule 33).

Each `images/<name>/Dockerfile` is read. An image a `FROM` or a `COPY --from=` pulls must name a
sha256 digest, `@sha256:` and 64 lowercase hex characters; a `FROM` or `--from` that names a stage
the file has already named, a stage's number, or `scratch`, pulls nothing. A `FROM` may instead be
a build argument whole, `${PYTHON_IMAGE}`, when `images/base/Dockerfile` gives that image and no
`ARG` in the file has a default, which would be a second copy. That file, the images' one home, may
hold nothing but its images' lines (`sds.checks.base_images`). A line that ends in a
backslash goes on to the next, and a comment line is dropped, as Docker drops it. Each
`.github/workflows/*.yml` or `*.yaml` is read a line at a time, and a line that names `uses` in a
form other than `uses: <action>`, such as a flow mapping, fails, so none is skipped.
The action or reusable workflow each `uses:` names must be pinned by a full commit id, `@` and 40
lowercase hex characters; an image that `docker://` names must be pinned by digest; and a path in
this repository, `./`, is pinned by the commit it's in.

What a Dockerfile adds from an address or installs is `dockerfile_fetches`' to judge, and the images
that every other file names, in a compose file, a workflow, or a runbook, `image_names`'.

The files are read as text; nothing is pulled and no tool is run. No Dockerfile, or no workflow, is
couldn't check, and so is a file that can't be read. A finding names the file and line.
"""

import re
from pathlib import Path
from typing import Final

from sds.checks.base_images import BASE_IMAGES, base_images
from sds.checks.dockerfile_fetches import fetches
from sds.checks.image_names import NAMING_SDS_IMAGES, YAML, image_keys, sds_images
from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.tree import files_in

THINGS = "images, actions, and installs"
IMAGES_DIRECTORY: Final = Path("images")
DOCKERFILE: Final = "Dockerfile"
# Docker's name for the empty image, which nothing is pulled for.
SCRATCH: Final = "scratch"
WORKFLOWS_DIRECTORY: Final = Path(".github/workflows")
DIGEST: Final = r"@sha256:[0-9a-f]{64}"
PINNED_IMAGE: Final = re.compile(rf"[^@\s]+{DIGEST}")
PINNED_ACTION: Final = re.compile(r"[^@\s]+@[0-9a-f]{40}")
FROM: Final = re.compile(r"FROM\s+(?:--\S+\s+)*(?P<image>\S+)(?:\s+AS\s+(?P<stage>\S+))?", re.I)
COPY_FROM: Final = re.compile(r"(?:COPY|ADD)\s.*?--from=(?P<image>\S+)", re.I)
ARG: Final = re.compile(r"ARG\s+(?P<given>.+)", re.I)
GIVEN: Final = re.compile(r"\$\{(?P<argument>[A-Z_]+)\}")
USES: Final = re.compile(
    r"\s*(?:-\s+)?uses:\s*(?P<quote>['\"]?)(?P<uses>[^'\"\s#]+)(?P=quote)\s*(?:#.*)?"
)
# Any line that names `uses`, in any form: one `USES` doesn't read fails, so none is skipped.
MENTIONS_USES: Final = re.compile(r"\buses\b['\"]?\s*:")


def check_image_pins(root: Path) -> Found:
    dockerfiles = sorted((root / IMAGES_DIRECTORY).glob(f"*/{DOCKERFILE}"))
    workflows = sorted(
        path
        for pattern in ("*.yml", "*.yaml")
        for path in (root / WORKFLOWS_DIRECTORY).glob(pattern)
    )
    if not dockerfiles:
        raise CouldntCheckError(f"{IMAGES_DIRECTORY} holds no {DOCKERFILE}")
    if not workflows:
        raise CouldntCheckError(f"{WORKFLOWS_DIRECTORY} holds no workflow")
    count, problems = 0, []
    home = root / BASE_IMAGES
    ours = frozenset(_image_of(path) for path in dockerfiles if path != home)
    base: frozenset[str] = frozenset()
    if home in dockerfiles:
        dockerfiles.remove(home)
        images, problems = base_images(_lines(root, home))
        base = frozenset(image.argument for image in images.values())
        count = len(images) + len(problems)
    for path in dockerfiles:
        examined, found = _dockerfile(_lines(root, path), path.relative_to(root), base)
        count, problems = count + examined, problems + found
    for path in workflows:
        examined, found = _workflow(_lines(root, path), path.relative_to(root))
        count, problems = count + examined, problems + found
    for path in files_in(root):
        examined, found = _names(root, path, ours)
        count, problems = count + examined, problems + found
    return Found(count, THINGS, tuple(problems))


def _image_of(dockerfile: Path) -> str:
    """The image's name, as the `Images` workflow gives it, for its directory under `images/`."""
    return f"sds-{dockerfile.parent.name.replace('_', '-')}"


def _names(root: Path, path: Path, ours: frozenset[str]) -> tuple[int, list[str]]:
    """The images that the file at `path` names, but by a Dockerfile's instructions."""
    count, problems = 0, []
    if path.suffix in YAML:
        count, problems = image_keys(_lines(root, root / path), path)
    if any(path.is_relative_to(each) for each in NAMING_SDS_IMAGES):
        examined, found = sds_images(_lines(root, root / path), path, ours)
        count, problems = count + examined, problems + found
    return count, problems


def _lines(root: Path, path: Path) -> list[str]:
    try:
        return path.read_bytes().decode("utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        name = path.relative_to(root)
        raise CouldntCheckError(f"{name} can't be read: {type(error).__name__}") from error


def _instructions(lines: list[str]) -> list[tuple[int, str]]:
    """Each instruction with the number of its first line, from 1, joined over backslashes."""
    joined: list[tuple[int, str]] = []
    start, waiting = 0, ""
    for number, line in enumerate(lines, start=1):
        if _is_a_comment(line):
            # Docker drops a comment line, even inside an instruction, and its backslash with it.
            continue
        if not waiting:
            start = number
        if line.rstrip().endswith("\\"):
            waiting += line.rstrip()[:-1] + " "
            continue
        joined.append((start, waiting + line))
        waiting = ""
    if waiting:
        joined.append((start, waiting))
    return joined


def _arguments(instructions: list[tuple[int, str]]) -> frozenset[str]:
    """The names a `FROM` can take: those an `ARG` gives before the first `FROM`, with no default.
    None when any `ARG` in the file has one."""
    names: set[str] = set()
    started = False
    for _, instruction in instructions:
        started = started or FROM.match(instruction.strip()) is not None
        found = ARG.match(instruction.strip())
        given = found["given"].split() if found else []
        if any("=" in name for name in given):
            return frozenset()
        if not started:
            names.update(given)
    return frozenset(names)


def _dockerfile(lines: list[str], name: Path, base: frozenset[str]) -> tuple[int, list[str]]:
    stages = {SCRATCH}
    instructions = _instructions(lines)
    count, problems = fetches(instructions, name)
    taken = base & _arguments(instructions)
    for number, instruction in instructions:
        pulled = FROM.match(instruction.strip()) or COPY_FROM.match(instruction.strip())
        if pulled is None:
            continue
        image = pulled["image"]
        argument = GIVEN.fullmatch(image)
        if argument is not None and argument["argument"] in taken and pulled.re is FROM:
            count += 1
        elif image.lower() not in stages and not image.isdigit():
            count += 1
            if PINNED_IMAGE.fullmatch(image) is None:
                problems.append(f"{name} line {number} pulls an image not pinned by digest")
        stage = pulled.groupdict().get("stage")
        if stage:
            stages.add(stage.lower())
    return count, problems


def _workflow(lines: list[str], name: Path) -> tuple[int, list[str]]:
    count, problems = 0, []
    for number, line in enumerate(lines, start=1):
        if _is_a_comment(line) or MENTIONS_USES.search(line) is None:
            continue
        count += 1
        used = USES.fullmatch(line)
        if used is None:
            problems.append(f"{name} line {number} has a uses: the check can't read")
            continue
        if not _pinned_use(used["uses"]):
            problems.append(f"{name} line {number} uses an action not pinned by commit or digest")
    return count, problems


def _is_a_comment(line: str) -> bool:
    return line.lstrip().startswith("#")


def _pinned_use(uses: str) -> bool:
    if uses.startswith("./"):
        return True
    if uses.startswith("docker://"):
        return PINNED_IMAGE.fullmatch(uses.removeprefix("docker://")) is not None
    return PINNED_ACTION.fullmatch(uses) is not None
