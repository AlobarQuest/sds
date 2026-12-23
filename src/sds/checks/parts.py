"""The one home of how the tests are split into parts that run apart from each other.

The tests are put in the order of their ids and cut into runs of about the same time, so a file's
tests, and the fixtures they share, mostly stay together. Every process works out the same cut from
the same tests, and a new test lands in a part with nobody listing it. Whether each test really ran
in one part is the tests check's to say, from the parts' reports.

`part_seconds.json` holds the measured seconds: a slow test under its own id, and the rest of each
file's tests together under the file's path. Only the balance rests on it. README.md says how to
write it again.
"""

import json
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

SECONDS_FILE = Path(__file__).with_name("part_seconds.json")
# A test at least this slow has its own entry: a file's average would hide it.
SLOW_SECONDS = 2.0
# What a test takes when nothing has measured its file.
UNMEASURED_SECONDS = 0.05
NAMED = re.compile(r"([1-9]\d*)/([1-9]\d*)", re.ASCII)


@dataclass(frozen=True)
class Part:
    number: int
    total: int

    def __post_init__(self) -> None:
        if not 1 <= self.number <= self.total:
            raise ValueError(f"there's no part {self.number} of {self.total}")

    def __str__(self) -> str:
        return f"{self.number}/{self.total}"

    @classmethod
    def named(cls, text: str) -> "Part":
        found = NAMED.fullmatch(text)
        if found is None:
            raise ValueError(f"{text!r} isn't a part, such as 2/4")
        return cls(int(found[1]), int(found[2]))


WHOLE = Part(1, 1)


def share_of(part: Part, tests: Iterable[str], measured: Mapping[str, float]) -> set[str]:
    """The tests that `part` runs. A test is in the part that the middle of its time falls in, or as
    near as leaves no part empty: one part's worth of tests can be a single slow one."""
    seconds = _seconds_of_each(sorted(set(tests)), measured)
    share = sum(seconds.values()) / part.total
    chosen, before, number, after = set(), 0.0, 0, len(seconds)
    for test, taken in seconds.items():
        after -= 1
        at = int((before + taken / 2) / share) + 1
        # At most one part on from the last test's, and leaving a test for each part still to come.
        number = min(max(at, number, part.total - after), number + 1, part.total)
        if number == part.number:
            chosen.add(test)
        before += taken
    return chosen


def _seconds_of_each(tests: list[str], measured: Mapping[str, float]) -> dict[str, float]:
    sharing = Counter(_file_of(test) for test in tests if test not in measured)

    def seconds(test: str) -> float:
        if test in measured:
            return measured[test]
        file = _file_of(test)
        return measured[file] / sharing[file] if file in measured else UNMEASURED_SECONDS

    # Never 0, so that the parts' share isn't either.
    return {test: max(seconds(test), 0.0001) for test in tests}


def _file_of(test: str) -> str:
    return test.split("::")[0]


def read_seconds() -> dict[str, float]:
    return json.loads(SECONDS_FILE.read_text())


def summed_up(seconds: Mapping[str, float]) -> dict[str, float]:
    """What `part_seconds.json` holds, from the seconds each test took."""
    entries: dict[str, float] = {}
    for test, taken in seconds.items():
        name = test if taken >= SLOW_SECONDS else _file_of(test)
        entries[name] = entries.get(name, 0.0) + taken
    return {name: round(taken, 2) for name, taken in sorted(entries.items())}
