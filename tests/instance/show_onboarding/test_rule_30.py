"""Rule 30 for what the instance prints of an onboarding: its reader on the server takes it whole,
or not at all."""

import json

import pytest

from sds.instance.onboarding_steps import Stand, Stands, shown_from, text_of
from tests.instance.show_onboarding.conftest import onboard

CLIENT, MEMBER = "client-a", "testclient-member"


@pytest.mark.parametrize("whose", ["member", "taken"])
def test_rule_30_what_was_written_is_read_back(request, whose):
    shown = onboard(request.getfixturevalue(whose)).shown()
    assert shown_from(text_of(shown), CLIENT, MEMBER) == shown


def spoiled(path, value):
    def change(given):
        *way, last = path
        for each in way:
            given = given[each]
        given[last] = value

    return change


@pytest.mark.parametrize(
    "change",
    [
        lambda given: given.pop("taking"),
        spoiled(["more"], 1),
        spoiled(["client"], "client-b"),
        spoiled(["member"], "another"),
        spoiled(["databases"], "database-resource-1"),
        spoiled(["databases"], [1]),
        spoiled(["parts"], []),
        lambda given: given["parts"].pop("first backup"),
        spoiled(["parts", "first backup"], "done"),
        spoiled(["parts", "first backup", "stands"], "fine"),
        spoiled(["parts", "first backup", "stands"], ["done"]),
        spoiled(["parts", "first backup", "why"], None),
        spoiled(["parts", "first update", "why"], ""),
        spoiled(["taking"], "app-uuid-1"),
        spoiled(["taking", "app"], 1),
        spoiled(["taking", "databases"], ["database-uuid-1"]),
        spoiled(["taking", "databases", "database-resource-1"], None),
        lambda given: given["taking"].pop("proposal"),
    ],
)
def test_rule_30_anything_else_is_not_read_at_all(taken, change):
    given = json.loads(text_of(onboard(taken).shown()))
    change(given)
    assert shown_from(json.dumps(given), CLIENT, MEMBER) is None


@pytest.mark.parametrize("text", ["", "[]", "not json", '{"client": 1, "client": 2}'])
def test_rule_30_text_that_isnt_one_object_is_not_read(text):
    assert shown_from(text, CLIENT, MEMBER) is None


def test_rule_30_only_done_needs_no_reason():
    assert Stand(Stands.DONE).why == ""
    for each in set(Stands) - {Stands.DONE}:
        with pytest.raises(ValueError, match="reason"):
            Stand(each)
    with pytest.raises(TypeError):
        bool(Stands.DONE)
