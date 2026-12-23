"""The one home of the images SDS's own are built from: `images/base/Dockerfile`, a `FROM` line for
each, which nothing builds (rule 33).

Each line is `FROM <registry>/<name>:<tag>@sha256:<64 hex> AS <stage>`, whole. It's a Dockerfile
because that's what Dependabot updates, and it needs the tag: it moves an image with no tag to
whatever `latest` names. The digest is what's pulled, so `pinned` leaves the tag out.

The other Dockerfiles take each image as a build argument with no default, named for its stage:
`PYTHON_IMAGE` for `python`. The `Images` workflow gives them, the image pins check refuses one that
isn't here, and the server kit's probe runs `python`.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final

BASE_IMAGES: Final = Path("images/base/Dockerfile")
PYTHON: Final = "python"
LINE: Final = re.compile(
    r"FROM (?P<name>[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/[a-z0-9._-]+)+):(?P<tag>\w[\w.-]*)"
    r"@(?P<digest>sha256:[0-9a-f]{64}) AS (?P<stage>[a-z]+)",
    re.ASCII,
)


class BaseImagesError(ValueError):
    """The home can't be read, or a line of it isn't an image's. The message says which."""


@dataclass(frozen=True)
class BaseImage:
    name: str
    tag: str
    digest: str
    stage: str

    @property
    def pinned(self) -> str:
        return f"{self.name}@{self.digest}"

    @property
    def argument(self) -> str:
        """The build argument the other Dockerfiles take it as."""
        return f"{self.stage.upper()}_IMAGE"


def base_images(lines: list[str]) -> tuple[dict[str, BaseImage], list[str]]:
    """Each image by its stage, and what's wrong with each line that isn't one."""
    images: dict[str, BaseImage] = {}
    problems: list[str] = []
    for number, line in enumerate(lines, start=1):
        if not line.strip() or line.startswith("#"):
            continue
        found = LINE.fullmatch(line)
        if found is None or found["stage"] in images:
            problems.append(
                f"{BASE_IMAGES} line {number} isn't one image named once, with its registry, its"
                " tag, and pinned by digest"
            )
            continue
        images[found["stage"]] = BaseImage(**found.groupdict())
    return images, problems


def read_base_images(root: Path) -> dict[str, BaseImage]:
    """Each image by its stage, or `BaseImagesError`."""
    try:
        lines = (root / BASE_IMAGES).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise BaseImagesError(f"{BASE_IMAGES} can't be read: {type(error).__name__}") from error
    images, problems = base_images(lines)
    if problems:
        raise BaseImagesError("; ".join(problems))
    return images
