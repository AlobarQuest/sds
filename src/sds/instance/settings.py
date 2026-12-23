"""Read an instance's settings when it starts: every setting, checked, or a refusal. A setting the
file leaves out has its default, or, with none, refuses."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from sds.instance.configuration_file import Contents, Statement, read_contents
from sds.instance.declarations import Declarations
from sds.instance.kinds import Setting, WrongTypeError
from sds.instance.setting_names import is_a_name


class SettingsRefusedError(Exception):
    """An instance doesn't start on these settings. No problem holds a value."""

    def __init__(self, problems: tuple[str, ...]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True, eq=False)
class Settings:
    """Every declared setting and its value. Made by `read_settings`."""

    _values: tuple[tuple[Setting[Any], object], ...] = field(repr=False)

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(setting.name for setting, _ in self._values)

    @property
    def declared(self) -> tuple[Setting[Any], ...]:
        return tuple(setting for setting, _ in self._values)

    def value_of[Value](self, setting: Setting[Value]) -> Value:
        for declared, value in self._values:
            if declared == setting:
                return cast(Value, value)
        raise LookupError(f"{setting.name}: it isn't one of the declared settings")


def read_settings(path: Path, declarations: Declarations) -> Settings:
    contents = read_contents(path)
    problems = _file_problems(contents, declarations) + _name_problems(contents, declarations)
    values = []
    if not contents.unread:
        for setting in declarations.settings:
            found = [s for s in contents.statements if s.name == setting.name]
            # What's after an unparsed line wasn't read, so nothing is known to be missing.
            if not found and contents.unparsed:
                continue
            if not found and setting.when_missing is not None:
                values.append((setting, setting.when_missing))
                continue
            if problem := _problem(setting, found):
                problems.append(f"{setting.name}: {problem}")
            else:
                values.append((setting, setting.typed(found[0].value)))
    if problems:
        raise SettingsRefusedError(tuple(problems))
    return Settings(tuple(values))


def _file_problems(contents: Contents, declarations: Declarations) -> list[str]:
    if contents.unread:
        return [f"the configuration file {contents.unread}"]
    if contents.unparsed is None:
        return []
    line, name = contents.unparsed.line, contents.unparsed.name
    if name in declarations.names:
        return [f"{name}: its line, {line}, doesn't parse"]
    return [f"the configuration file doesn't parse, at line {line}"]


def _name_problems(contents: Contents, declarations: Declarations) -> list[str]:
    undeclared = [s for s in contents.statements if s.name not in declarations.names]
    return list(dict.fromkeys(_undeclared(statement) for statement in undeclared))


def _undeclared(statement: Statement) -> str:
    if is_a_name(statement.name):
        return f"{statement.name}: nothing declares it"
    return f"line {statement.line}: what it names can't be a setting's name"


def _problem(setting: Setting[Any], found: list[Statement]) -> str | None:
    if not found:
        return "it's missing"
    if len(found) > 1:
        return "it's in the file more than once"
    try:
        value = setting.typed(found[0].value)
    except WrongTypeError as error:
        return str(error)
    if not setting.allows(value):
        return f"it's outside what the code allows: {setting.limit}"
    return None
