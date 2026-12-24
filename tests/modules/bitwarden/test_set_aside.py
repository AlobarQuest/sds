"""The values a rotation set aside at Bitwarden, found by their secret's name alone."""

import pytest

from sds.modules.bitwarden.temporary import temporary_key
from tests.modules.bitwarden.conftest import WORK

NAME = "database_password"


def test_each_works_value_for_the_name_is_given(made):
    made.holds_temporary(value="made-up-first")
    made.holds_temporary(work=f"{WORK} again", value="made-up-second")

    found = made.temporary().set_aside(NAME)
    assert {each.reveal() for each in found} == {"made-up-first", "made-up-second"}


def test_no_other_secrets_value_is_given(made):
    made.holds(NAME)
    made.holds_temporary(name=f"{NAME}_kept")
    made.holds_temporary(key=temporary_key(WORK, NAME) + "0")
    made.holds_temporary(project_id=made.other_project_id)

    assert made.temporary().set_aside(NAME) == ()


def test_a_bitwarden_that_cant_be_read_gives_none(made, monkeypatch):
    def broken(*given):
        raise OSError("made-up failure")

    made.holds_temporary()
    monkeypatch.setattr(made.sdk, "get", broken)

    assert made.temporary().set_aside(NAME) is None


def test_a_name_sds_doesnt_rotate_is_refused(made):
    with pytest.raises(ValueError):
        made.temporary().set_aside("api_key")
