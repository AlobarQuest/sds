import pytest

from sds.identity_and_secrets.commands import command


def test_plain_text_passes_in_both_places():
    built = command(["tool", "--verbose"], {"MODE": "read"})
    assert built.arguments == ("tool", "--verbose")
    assert built.environment() == {"MODE": "read"}


def test_the_environment_holds_only_what_is_given(held):
    assert command(["tool"], {"TOKEN": held}).environment().keys() == {"TOKEN"}


@pytest.mark.parametrize("name", ["1TOKEN", "TO KEN", "", "TOKEN=x"])
def test_a_variables_name_is_checked(held, name):
    with pytest.raises(ValueError, match="variable's name"):
        command(["tool"], {name: held})


@pytest.mark.parametrize("value", [1, None, b"bytes"])
def test_a_variables_value_is_text_or_a_secrets_value(value):
    with pytest.raises(ValueError, match="TOKEN"):
        command(["tool"], {"TOKEN": value})


def test_an_argument_is_text():
    with pytest.raises(ValueError, match="argument 1 isn't text"):
        command(["tool", 1], {})


def test_a_command_names_its_program():
    with pytest.raises(ValueError, match="program"):
        command([], {})


def test_a_lowercase_variable_passes():
    assert command(["tool"], {"https_proxy": "proxy"}).environment() == {"https_proxy": "proxy"}


@pytest.mark.parametrize("arguments", ["tool --verbose", b"tool"])
def test_arguments_are_a_list_not_one_text(arguments):
    with pytest.raises(ValueError, match="list of text"):
        command(arguments, {})
