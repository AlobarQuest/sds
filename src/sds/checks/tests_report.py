"""The report of one run of pytest, for the whole suite or for one part of it.

`pytest_report` writes it inside pytest, and in CI a part's job hands it on, with pytest's exit code
in it, to the job that combines the parts. It's checked each time it's read (rule 30).
"""

import json
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from sds.checks.json_object import object_from
from sds.checks.parts import Part
from sds.checks.run_check import CouldntCheckError


@dataclass(frozen=True)
class Report:
    """`collected` is every test, whichever part ran. The rest is about the tests that ran."""

    part: Part
    collected: list[str]
    collection_errors: dict[str, str] = field(default_factory=dict)
    outcomes: dict[str, list[str]] = field(default_factory=dict)
    details: dict[str, str] = field(default_factory=dict)
    seconds: dict[str, float] = field(default_factory=dict)
    # pytest's exit code, which pytest can't put in its own report.
    code: int | None = None

    def written(self) -> str:
        return json.dumps(asdict(self) | {"part": str(self.part)})

    def ended(self, code: int) -> "Report":
        return replace(self, code=code)


def read_report(text: bytes) -> Report:
    given = object_from(text)
    try:
        if given is None:
            raise ValueError("it isn't one JSON object")
        return Report(
            part=Part.named(_is(str, given["part"])),
            collected=_each(str, given["collected"]),
            collection_errors=_values(str, given["collection_errors"]),
            outcomes={
                test: _each(str, outcomes)
                for test, outcomes in _is(dict, given["outcomes"]).items()
            },
            details=_values(str, given["details"]),
            seconds=_values(float, given["seconds"]),
            code=None if given["code"] is None else _is(int, given["code"]),
        )
    except (KeyError, ValueError) as error:
        raise CouldntCheckError(f"a report of the tests can't be read: {error}") from error


def _is(kind: type, value: object) -> Any:
    if type(value) is not kind:
        raise ValueError(f"it holds a {type(value).__name__} where a {kind.__name__} belongs")
    return value


def _each(kind: type, value: object) -> list[Any]:
    return [_is(kind, each) for each in _is(list, value)]


def _values(kind: type, value: object) -> dict[str, Any]:
    return {name: _is(kind, each) for name, each in _is(dict, value).items()}
