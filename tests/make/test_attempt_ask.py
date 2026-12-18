"""Make's attempt ask: what the model loop is asked, as text and read back."""

import json

import pytest

from sds.make.attempt import ASK_KEYS, AttemptAsk, attempt_asked

ASK = AttemptAsk(
    launch="launch-1",
    restatement="Show prices on the menu.",
    what_would_change="The menu page.",
    tasks=("Add a price column.",),
    may_touch=("app/menu.py",),
    commands=("test",),
    time_limit_s=600,
)


def test_an_ask_reads_back_as_itself_with_its_tasks():
    assert attempt_asked(ASK.text()) == ASK


def test_an_ask_placed_before_tasks_reached_make_reads_as_having_none():
    body = json.loads(ASK.text())
    del body["tasks"]
    assert attempt_asked(json.dumps(body)).tasks == ()


@pytest.mark.parametrize("changed", [{"tasks": "one text"}, {"tasks": [7]}, {"another": 1}])
def test_an_ask_of_another_shape_is_refused(changed):
    body = json.loads(ASK.text()) | changed
    assert set(body) - ASK_KEYS or body["tasks"] != list(ASK.tasks)
    with pytest.raises(ValueError, match="contract's shape"):
        attempt_asked(json.dumps(body))
