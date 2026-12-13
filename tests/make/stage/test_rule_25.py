"""Rule 25 at Make: a module acts only on what its piece of work names. Each call may act on what
the work names, or nothing, and only the remove deletes (`made/`)."""

import pytest

from tests.make.stage.conftest import MEMBER, AtMake


@pytest.mark.parametrize("asked", ["head", "form", "start", "install", "close", "write"])
def test_rule_25_each_call_acts_only_on_what_the_work_names_and_deletes_nothing(asked):
    at = AtMake()
    steps = {"head": lambda: at, "form": at.to_the_spec_form}
    steps |= {"start": at.to_the_start, "install": at.to_the_install}
    steps |= {"close": at.to_the_close, "write": at.to_the_write}
    steps[asked]()
    call = at.call()
    assert set(call.may_act_on) <= at.given().named()
    assert set(call.may_act_on) <= {MEMBER}
    assert call.may_delete == ()
