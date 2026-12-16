"""Rule 13, Make for a change's part: a model never holds a secret. Make for a change asks a model
for the change, and no ask, nor anything passed with it, holds a secret's shape.
The model station's adapter, which holds the vendor's credential (D-170), never gives it to the
model: `tests/make/change/test_rule_13.py` shows that.
"""

from sds.checks.secret_shapes import kinds_in


def test_rule_13_make_for_a_change_gives_its_model_no_secret(making_a_change):
    flow = making_a_change.run_at_make()

    given = [text for asked in flow.model.placed for text in (asked.call.ask, *asked.passed)]
    assert flow.model.placed
    assert [kind for text in given for kind in kinds_in(text)] == []
