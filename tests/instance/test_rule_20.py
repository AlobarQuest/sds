"""Rule 20: an instance checks its settings when it starts. A bad one refuses, and is named."""

from typing import Any

import pytest

from sds.instance.declarations import Declarations
from sds.instance.kinds import (
    BitwardenId,
    BoundedName,
    Choices,
    DeclarationRefusedError,
    HttpsAddress,
    PrivateName,
    SecretName,
    Switch,
    WholeNumber,
    WholeNumberOrNone,
)
from sds.instance.settings import SettingsRefusedError, read_settings

LIMIT = WholeNumber(
    name="limit", meaning="How many times.", lowest=1, highest=5, zero_allowed=False
)
HOLD = WholeNumberOrNone(
    name="hold", meaning="How many hours.", lowest=1, highest=9, zero_allowed=False
)
DAYS = Choices(
    name="days", meaning="On which days.", allowed=frozenset({"mon", "tue"}), none_allowed=False
)
RESTARTS = Switch(name="restarts", meaning="Whether it restarts.")
LOGIN = SecretName(name="login", meaning="Which secret.", allowed=frozenset({"first", "second"}))
ALL = (LIMIT, HOLD, DAYS, RESTARTS, LOGIN)

LINES = {
    "limit": "3",
    "hold": "4",
    "days": '["mon"]',
    "restarts": "false",
    "login": '"first"',
}


def text(**changes):
    lines = LINES | changes
    return "".join(f"{name} = {value}\n" for name, value in lines.items() if value is not None)


def test_rule_20_good_settings_are_all_given_back(read):
    settings = read(text(), *ALL)
    assert settings.names == ("limit", "hold", "days", "restarts", "login")
    assert settings.value_of(LIMIT) == 3
    assert settings.value_of(HOLD) == 4
    assert settings.value_of(DAYS) == frozenset({"mon"})
    assert settings.value_of(RESTARTS) is False
    assert settings.value_of(LOGIN) == "first"


@pytest.mark.parametrize("name", LINES)
def test_rule_20_a_missing_setting_refuses_and_is_named(refused, name):
    assert refused(text(**{name: None}), *ALL) == (f"{name}: it's missing",)


def test_rule_20_an_undeclared_name_refuses_and_is_named(refused):
    assert refused(text(extra="1"), *ALL) == ("extra: nothing declares it",)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("limit", "true"),
        ("limit", "3.0"),
        ("limit", "nan"),
        ("limit", "inf"),
        ("limit", '"3"'),
        ("limit", "[3]"),
        ("limit", "{ a = 3 }"),
        ("limit", "2026-01-01"),
        ("limit", '"none"'),
        ("hold", "false"),
        ("hold", "4.5"),
        ("hold", '"4"'),
        ("hold", '"None"'),
        ("hold", "[]"),
        ("days", '"mon"'),
        ("days", "[1]"),
        ("days", '["mon", true]'),
        ("days", '[["mon"]]'),
        ("days", '"none"'),
        ("restarts", "0"),
        ("restarts", "1"),
        ("restarts", '"false"'),
        ("restarts", "[]"),
        ("login", "1"),
        ("login", "true"),
        ("login", '["first"]'),
    ],
)
def test_rule_20_a_wrong_type_refuses_and_is_named(refused, name, value):
    (problem,) = refused(text(**{name: value}), *ALL)
    assert problem.startswith(f"{name}: it isn't ")


@pytest.mark.parametrize(
    ("name", "value"),
    [("limit", "6"), ("hold", "10"), ("days", '["wed"]'), ("login", '"third"')],
)
def test_rule_20_a_value_outside_its_limit_refuses_and_is_named(refused, name, value):
    (problem,) = refused(text(**{name: value}), *ALL)
    assert problem.startswith(f"{name}: it's outside what the code allows")


@pytest.mark.parametrize("again", ["limit = 3", "limit = 4", '"limit" = 3', "limit = 99"])
def test_rule_20_a_setting_that_is_there_twice_refuses_and_is_named(refused, again):
    assert refused(f"{text()}{again}\n", *ALL) == ("limit: it's in the file more than once",)


def test_rule_20_every_bad_setting_is_in_one_answer(refused):
    bad = text(limit="6", hold="true", days=None, restarts="1", extra="1")
    assert refused(f'{bad}login = "first"\n', *ALL) == (
        "extra: nothing declares it",
        "limit: it's outside what the code allows: from 1 to 5",
        "hold: it isn't a whole number or the text none",
        "days: it's missing",
        "restarts: it isn't true or false",
        "login: it's in the file more than once",
    )


def test_rule_20_the_refusal_says_every_problem(refused, read):
    with pytest.raises(SettingsRefusedError) as refusal:
        read(text(limit="6", hold=None), *ALL)
    assert str(refusal.value) == (
        "limit: it's outside what the code allows: from 1 to 5; hold: it's missing"
    )


def test_rule_20_a_missing_file_refuses(configuration_file):
    with pytest.raises(SettingsRefusedError) as refusal:
        read_settings(configuration_file, Declarations(ALL))
    assert refusal.value.problems == ("the configuration file is missing",)


def test_rule_20_a_missing_file_refuses_when_nothing_is_declared(configuration_file):
    with pytest.raises(SettingsRefusedError):
        read_settings(configuration_file, Declarations(()))


def test_rule_20_a_directory_refuses(tmp_path):
    with pytest.raises(SettingsRefusedError) as refusal:
        read_settings(tmp_path, Declarations(ALL))
    assert refusal.value.problems == ("the configuration file isn't a file",)


def test_rule_20_a_file_that_cannot_be_opened_refuses(configuration_file):
    configuration_file.write_text(text())
    configuration_file.chmod(0)
    with pytest.raises(SettingsRefusedError) as refusal:
        read_settings(configuration_file, Declarations(ALL))
    assert refusal.value.problems == ("the configuration file can't be read: PermissionError",)


@pytest.mark.parametrize(
    "unparsed",
    ["limit", "limit = ", "= 3", "limit = 3 hold = 4", '[limit\n"', 'x = """\n', "x = [1,\n"],
)
def test_rule_20_a_file_that_does_not_parse_refuses(refused, unparsed):
    problems = refused(unparsed, *ALL)
    assert "doesn't parse" in problems[0]


def test_rule_20_a_file_that_is_not_text_refuses(refused):
    assert refused(b"limit = 3 # \xff\n", *ALL) == ("the configuration file isn't UTF-8 text",)


def test_rule_20_the_setting_on_a_line_that_does_not_parse_is_named(refused):
    assert refused("limit = 3\nhold = abc\n", *ALL) == ("hold: its line, 2, doesn't parse",)


def test_rule_20_a_bad_setting_before_a_line_that_does_not_parse_is_named_too(refused):
    assert refused("limit = 6\n\n!\nhold = 4\n", *ALL) == (
        "the configuration file doesn't parse, at line 3",
        "limit: it's outside what the code allows: from 1 to 5",
    )


@pytest.mark.parametrize("table", ["[limit]\n", "[[limit]]\n", "limit.a = 3\n"])
def test_rule_20_a_table_is_not_a_setting(refused, table):
    assert refused(f"{table}", LIMIT) == ("limit: it isn't a whole number",)


SERVICE = HttpsAddress(name="service", meaning="Where the service is.")
WHO = BoundedName(name="who", meaning="Which one.", longest=40)
CONTAINER = PrivateName(name="container", meaning="Which container.")


@pytest.mark.parametrize(
    ("setting", "value", "problem"),
    [
        (SERVICE, "1", "service: it isn't an https:// address as text"),
        (
            SERVICE,
            '["https://login.example.test/"]',
            "service: it isn't an https:// address as text",
        ),
        (SERVICE, "true", "service: it isn't an https:// address as text"),
        (CONTAINER, "1", "container: it isn't a container's name as text"),
        (CONTAINER, '["a"]', "container: it isn't a container's name as text"),
        (WHO, "1", "who: it isn't a name as text"),
        (WHO, '["a"]', "who: it isn't a name as text"),
        (WHO, "{ a = 1 }", "who: it isn't a name as text"),
    ],
)
def test_rule_20_a_wrong_type_for_an_address_or_a_name_refuses_and_is_named(
    refused, setting, value, problem
):
    assert refused(f"{setting.name} = {value}\n", setting) == (problem,)


@pytest.mark.parametrize(
    ("setting", "value"),
    [(SERVICE, '"http://login.example.test/"'), (WHO, '"a b"')],
)
def test_rule_20_an_address_or_a_name_outside_its_limit_refuses_and_is_named(
    refused, setting, value
):
    (problem,) = refused(f"{setting.name} = {value}\n", setting)
    assert problem.startswith(f"{setting.name}: it's outside what the code allows")


MAY_BE_LEFT_OUT = HttpsAddress(name="service", meaning="Where the service is.", optional=True)


def test_rule_20_an_optional_address_left_out_is_empty_and_one_given_is_checked(read, refused):
    assert read("", MAY_BE_LEFT_OUT).value_of(MAY_BE_LEFT_OUT) == ""
    given = "https://login.example.test/"
    assert read(f'service = "{given}"\n', MAY_BE_LEFT_OUT).value_of(MAY_BE_LEFT_OUT) == given
    for bad in ('""', '"http://login.example.test/"', "1"):
        (problem,) = refused(f"service = {bad}\n", MAY_BE_LEFT_OUT)
        assert problem.startswith("service: ")


def test_rule_20_an_address_says_whether_its_optional_as_true_or_false():
    said: Any = "yes"
    with pytest.raises(DeclarationRefusedError):
        HttpsAddress(name="service", meaning="Where the service is.", optional=said)


PROJECT = BitwardenId(name="project", meaning="Which project.")
# A made-up ID, of the form `uuid.uuid4` gives.
AN_ID = "8b2e4f2c-1d3a-4b5c-9e8f-7a6b5c4d3e2f"


def test_rule_20_a_good_bitwarden_id_is_given_back(read):
    assert read(f'project = "{AN_ID}"\n', PROJECT).value_of(PROJECT) == AN_ID


@pytest.mark.parametrize("value", ["1", "true", f'["{AN_ID}"]', f'{{ id = "{AN_ID}" }}'])
def test_rule_20_a_wrong_type_for_a_bitwarden_id_refuses_and_is_named(refused, value):
    problems = refused(f"project = {value}\n", PROJECT)
    assert problems == ("project: it isn't a Bitwarden ID as text",)


@pytest.mark.parametrize("value", [AN_ID.upper(), f"{{{AN_ID}}}", f"{AN_ID} ", ""])
def test_rule_20_a_bitwarden_id_outside_its_limit_refuses_and_is_named(refused, value):
    problems = refused(f'project = "{value}"\n', PROJECT)
    assert problems == ("project: it's outside what the code allows: a UUID in lowercase hex",)
    assert AN_ID not in str(problems)
    assert AN_ID.upper() not in str(problems)
