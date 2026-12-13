"""Rule 25 at Make: a module acts only on what its piece of work names. Each call may act on what
the work names, or nothing, and only the remove deletes: the launch it names, which this round's
start gave, so the work names it at Make."""

import pytest

from tests.make.stage.conftest import LAUNCH, MEMBER, AtMake


@pytest.mark.parametrize("asked", ["head", "form", "start", "install", "close", "write", "lock"])
def test_rule_25_each_call_acts_only_on_what_the_work_names_and_deletes_nothing(asked):
    at = AtMake()
    steps = {"head": lambda: at, "form": at.to_the_spec_form}
    steps |= {"start": at.to_the_start, "install": at.to_the_install}
    steps |= {"close": at.to_the_close, "write": at.to_the_write, "lock": at.nothing_to_write}
    steps[asked]()
    call = at.call()
    assert set(call.may_act_on) <= at.given().named()
    assert set(call.may_act_on) <= {MEMBER}
    assert call.may_delete == ()


def test_rule_25_the_remove_says_it_deletes_the_launch_which_the_work_names():
    at = AtMake().made()
    call = at.call()
    assert call.may_delete == (LAUNCH,)
    assert set(call.may_delete) <= set(call.may_act_on) <= at.given().named()


def test_rule_25_the_remove_after_an_install_that_changed_nothing_deletes_only_the_launch():
    at = AtMake().already_there()
    call = at.call()
    assert call.may_delete == (LAUNCH,)
    assert set(call.may_delete) <= set(call.may_act_on) <= at.given().named()
