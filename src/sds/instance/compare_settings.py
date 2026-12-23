"""Compare the settings in use with the settings the record says. It reports, and blocks nothing."""

from collections.abc import Mapping

from sds.checks.result import Result
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.instance.kinds import WrongTypeError
from sds.instance.setting_names import is_a_name
from sds.instance.settings import Settings

NAME = "settings and the record"


def compare_settings(in_use: Settings, recorded: Mapping[str, object]) -> Result:
    """`recorded` is each setting's name and its value, as a configuration file holds it. One left
    out says its default, when it has one."""
    return run_check(NAME, lambda: _compare(in_use, recorded))


def _compare(in_use: Settings, recorded: Mapping[str, object]) -> Found:
    if type(in_use) is not Settings:
        raise CouldntCheckError("the settings in use can't be read")
    said = _read(recorded)
    problems = []
    unchecked = []
    for setting in in_use.declared:
        if setting.name not in said:
            default = setting.when_missing
            if default is not None and default == in_use.value_of(setting):
                continue
            problems.append(f"{setting.name}: the record doesn't say it")
            continue
        try:
            value = setting.typed(said[setting.name])
        except WrongTypeError as error:
            unchecked.append(f"{setting.name}: what the record says can't be read: {error}")
            continue
        # The limit isn't asked: a release can narrow it after a setting is recorded.
        if value != in_use.value_of(setting):
            problems.append(f"{setting.name}: the record says something else")
    extra = [name for name in said if name not in in_use.names]
    problems += dict.fromkeys(_only_recorded(name) for name in extra)
    return Found(len(in_use.names) + len(extra), "settings", tuple(problems), tuple(unchecked))


def _read(recorded: Mapping[str, object]) -> dict[str, object]:
    if not isinstance(recorded, Mapping):
        raise CouldntCheckError("the record's settings can't be read: they aren't names and values")
    try:
        return dict(recorded)
    except Exception as error:
        # The error's own words can hold a value, so only its type is kept.
        reason = f"the record's settings can't be read: {type(error).__name__}"
        raise CouldntCheckError(reason) from None


def _only_recorded(name: object) -> str:
    if is_a_name(name):
        return f"{name}: only the record says it"
    return "a name that only the record says can't be a setting's name"
