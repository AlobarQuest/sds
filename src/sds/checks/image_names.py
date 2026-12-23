"""The images that files other than a Dockerfile name, each of which must be by digest (rule 33),
for the image pins check (`image_pins_check`).

- In every YAML file of the tree, a workflow or a deploy kit's compose file: the value of each
  `image:` key, and of a workflow's `container:` given an image alone, is a name and
  `@sha256:` with 64 lowercase hex characters. A compose file holds no value, so it may take the
  digest from a variable that has to be set, `@sha256:${NAME:?}`. A line that names one of those
  keys in a form this doesn't read, such as a flow mapping, fails, so none is skipped.
- In every file under `deploy/` and `docs/operations/`: each image of SDS's own, named for a
  directory of `images/`, is followed by its digest, or by `@sha256:<digest>` where a person fills
  it in. A tag alone, or no tag, fails.

The files are read as text, a line at a time.
"""

import re
from pathlib import Path
from typing import Final

YAML: Final = frozenset({".yml", ".yaml"})
NAMING_SDS_IMAGES: Final = (Path("deploy"), Path("docs/operations"))
PINNED: Final = re.compile(r"[^@\s]+@sha256:(?:[0-9a-f]{64}|\$\{[A-Z][A-Z0-9_]*:\?\})")
KEY: Final = re.compile(
    r"\s*(?:-\s+)?(?P<key>image|container):"
    r"(?:\s+(?P<quote>['\"]?)(?P<value>[^'\"\s#{\[|>&*][^'\"\s]*)(?P=quote))?\s*(?:\s#.*)?"
)
# Any line that names either key, in any form: one `KEY` doesn't read fails, so none is skipped.
MENTIONS_KEY: Final = re.compile(
    r"(?<![\w.-])(?:(?:image|container)\s*:(?:\s|$)|(['\"])(?:image|container)\1\s*:)"
)
A_KEY: Final = re.compile(r"\s*[\w-]+:(?:\s|$)")
DIGEST_GIVEN: Final = r"(?::[\w.-]+)?@sha256:(?:[0-9a-f]{64}(?![0-9a-f])|<digest>)"


def image_keys(lines: list[str], name: Path) -> tuple[int, list[str]]:
    """How many images the YAML file `name` gives by key, and what's wrong with each that isn't
    by digest."""
    count, problems = 0, []
    for number, line in enumerate(lines, start=1):
        if line.lstrip().startswith("#") or MENTIONS_KEY.search(line) is None:
            continue
        found = KEY.fullmatch(line)
        key, value = (found["key"], found["value"]) if found is not None else (None, None)
        if key == "container" and value is None and _holds_keys(lines[number:]):
            # A mapping, whose own `image:` is on a line of its own.
            continue
        count += 1
        if value is None:
            problems.append(f"{name} line {number} has an image: the check can't read")
        elif PINNED.fullmatch(value) is None:
            problems.append(f"{name} line {number} names an image not pinned by digest")
    return count, problems


def _holds_keys(after: list[str]) -> bool:
    """Whether the first line of content of those `after` a key is another key's."""
    content = (line for line in after if line.strip() and not line.lstrip().startswith("#"))
    return A_KEY.match(next(content, "")) is not None


def sds_images(lines: list[str], name: Path, images: frozenset[str]) -> tuple[int, list[str]]:
    """How many times the file `name` names one of `images`, SDS's own, and each time it isn't by
    digest."""
    if not images:
        return 0, []
    any_image = "|".join(sorted(map(re.escape, images)))
    # With its registry, or with a tag or a digest: any other mention isn't an image's name.
    named = re.compile(
        rf"(?:(?<![\w./-])[\w-]+(?:\.[\w-]+)+(?::\d+)?/(?:[\w.-]+/)*(?:{any_image})(?![\w-])"
        rf"|(?<![\w-])(?:{any_image})(?=[:@][\w<$]))(?P<pin>{DIGEST_GIVEN})?"
    )
    count, problems = 0, []
    for number, line in enumerate(lines, start=1):
        for found in named.finditer(line):
            count += 1
            if found["pin"] is None:
                problems.append(f"{name} line {number} names an SDS image not by its digest")
    return count, problems
