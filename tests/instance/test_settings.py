import dataclasses
import os
import traceback

import pytest

from sds.instance.declarations import Declarations
from sds.instance.kinds import Members, SecretName, Switch, WholeNumber, WholeNumberOrNone
from sds.instance.settings import SettingsRefusedError, read_settings

HIDDEN = "hidden-9f3a"
RANGE = {"lowest": 1, "highest": 5, "zero_allowed": False}
LIMIT = WholeNumber(name="limit", meaning="How many.", **RANGE)
HOLD = WholeNumberOrNone(name="hold", meaning="How long.", **RANGE)
DAYS = Members(name="days", meaning="Which.", allowed=frozenset({"mon"}), none_allowed=True)
RESTARTS = Switch(name="restarts", meaning="Whether.")
LOGIN = SecretName(name="login", meaning="Which.", allowed=frozenset({"first"}))
ALL = (LIMIT, HOLD, DAYS, RESTARTS, LOGIN)


@pytest.mark.parametrize("name", ["limit", "hold", "days", "restarts", "login", "other"])
@pytest.mark.parametrize(
    "value",
    [
        f'"{HIDDEN}"',
        f'["{HIDDEN}"]',
        f'["mon", "{HIDDEN}"]',
        f'["{HIDDEN}", "{HIDDEN}"]',
        f'{{ "{HIDDEN}" = 1 }}',
        f"{HIDDEN}",
        f'"{HIDDEN}',
        f'"{HIDDEN}\\q"',
        f'"a" "{HIDDEN}"',
        f'1\n"{HIDDEN}" = 1',
        f'1\n["{HIDDEN}"]',
        f'1\n{HIDDEN}="',
        f'1\nother."{HIDDEN}" = 1',
    ],
)
def test_a_refusal_does_not_hold_the_value(configuration_file, name, value):
    configuration_file.write_text(f"{name} = {value}\n")
    with pytest.raises(SettingsRefusedError) as refusal:
        read_settings(configuration_file, Declarations(ALL))
    shown = [repr(refusal.value), *traceback.format_exception(refusal.value)]
    assert HIDDEN not in "".join(shown)
    assert refusal.value.__cause__ is None
    assert refusal.value.__context__ is None


def test_a_refusal_does_not_hold_a_number(refused):
    assert "73519" not in "".join(refused("limit = 73519\nhold = 73519.5", *ALL))


def test_a_refusal_does_not_hold_bytes_that_are_not_text(configuration_file):
    configuration_file.write_bytes(b"limit = \xff" + HIDDEN.encode())
    with pytest.raises(SettingsRefusedError) as refusal:
        read_settings(configuration_file, Declarations(ALL))
    assert refusal.value.__context__ is None


def test_a_name_that_cannot_be_a_settings_name_is_given_by_its_line(refused):
    problems = refused(f'limit = 3\n"{HIDDEN}" = 1\n', LIMIT)
    assert problems == ("line 2: what it names can't be a setting's name",)


def test_a_member_that_is_there_twice_refuses(refused):
    assert refused('days = ["mon", "mon"]', DAYS) == (
        "days: it isn't a list that has each member once",
    )


@pytest.mark.parametrize("value", ["[" * 100_000, "1" * 10_000])
def test_a_value_too_long_for_the_parser_refuses(refused, value):
    assert refused(f"limit = {value}", LIMIT) == ("limit: its line, 1, doesn't parse",)


def test_a_pipe_refuses_and_does_not_wait(configuration_file):
    os.mkfifo(configuration_file)
    with pytest.raises(SettingsRefusedError, match="isn't a file"):
        read_settings(configuration_file, Declarations(ALL))


def test_a_path_with_a_loop_refuses(configuration_file):
    configuration_file.symlink_to(configuration_file)
    with pytest.raises(SettingsRefusedError, match="can't be read: OSError"):
        read_settings(configuration_file, Declarations(ALL))


def test_a_path_with_a_nul_in_it_refuses(tmp_path):
    with pytest.raises(SettingsRefusedError, match="can't be read: ValueError"):
        read_settings(tmp_path / "a\0b", Declarations(ALL))


@pytest.mark.parametrize("table", ["[{}]", "[[{}]]", "[{}.a]", "{}.a = 1", "{} = {{ a = 1 }}"])
@pytest.mark.parametrize("setting", ALL, ids=lambda setting: setting.name)
def test_no_kind_of_setting_is_a_table(refused, setting, table):
    (problem,) = refused(table.format(setting.name), setting)
    assert problem.startswith(f"{setting.name}: it isn't ")


@pytest.mark.parametrize("header", ["[other]", "[[other]]"])
def test_what_is_under_a_table_is_never_given_back(refused, header):
    assert refused(f"{header}\nlimit = 3\n", LIMIT) == ("other: nothing declares it",)


def test_a_statement_with_too_many_lines_refuses(read, refused):
    def text(lines):
        return "days = [\n" + "\n" * (lines - 2) + '"mon"]\n'

    assert read(text(200), DAYS).value_of(DAYS) == {"mon"}
    assert refused(text(201), DAYS) == ("days: its line, 1, doesn't parse",)


def test_comments_blank_lines_and_values_over_several_lines_are_read(read):
    text = '# About days.\r\n\r\ndays = [\r\n  "mon", # The first.\r\n]\r\nlimit = 2 # Two.'
    settings = read(text, LIMIT, DAYS)
    assert (settings.value_of(LIMIT), settings.value_of(DAYS)) == (2, {"mon"})


def test_a_name_inside_a_value_is_not_a_second_setting(read):
    assert read('login = """\\\n  first"""\nlimit = 2\n', LIMIT, LOGIN).value_of(LIMIT) == 2


def test_no_settings_are_read_when_nothing_is_declared(read):
    assert read("# Nothing.\n").names == ()


def test_settings_cannot_be_changed(read):
    settings = read("limit = 2\n", LIMIT)
    for name in ("_values", "names", "another"):
        with pytest.raises((dataclasses.FrozenInstanceError, AttributeError)):
            setattr(settings, name, ())
    assert type(settings.declared) is tuple
    assert settings.value_of(LIMIT) == 2


def test_given_members_cannot_be_changed(read):
    assert type(read('days = ["mon"]', DAYS).value_of(DAYS)) is frozenset


def test_a_change_to_the_file_does_not_change_settings_already_read(read, configuration_file):
    settings = read("limit = 2\n", LIMIT)
    configuration_file.write_text("limit = 3\n")
    assert settings.value_of(LIMIT) == 2


def test_a_setting_that_is_not_declared_has_no_value(read):
    settings = read("limit = 2\n", LIMIT)
    with pytest.raises(LookupError, match="hold"):
        settings.value_of(HOLD)


def test_another_declaration_of_the_same_name_has_no_value(read):
    wider = dataclasses.replace(LIMIT, highest=500)
    with pytest.raises(LookupError, match="limit"):
        read("limit = 2\n", LIMIT).value_of(wider)


def test_settings_do_not_show_their_values(read):
    assert "first" not in repr(read('login = "first"\n', LOGIN))
