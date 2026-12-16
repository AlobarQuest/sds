"""Rule 13, Make for a change's part: a model never holds a secret. Make for a change asks a model
for the change, and no ask, nor anything passed with it, holds a secret's shape.

Make for a change isn't built (B1), so this fails until it is: `recorded_failures.toml` lists it.
B1's model station holds a vendor's credential (D-170); its test should also show the model is never
given that credential.
"""

from sds.checks.secret_shapes import kinds_in


def test_rule_13_make_for_a_change_gives_its_model_no_secret(making_a_change):
    flow = making_a_change.run_at_make()

    given = [text for asked in flow.model.placed for text in (asked.call.ask, *asked.passed)]
    assert flow.model.placed
    assert [kind for text in given for kind in kinds_in(text)] == []
