"""Rule 13, Make for a change's part: a model never holds a secret. Make for a change asks a model
for the change, and nothing the model is given holds a secret's shape.

Make for a change isn't built (B1), so this fails until it is: `recorded_failures.toml` lists it.
"""

from sds.checks.secret_shapes import kinds_in


def test_rule_13_make_for_a_change_gives_its_model_no_secret(making_a_change):
    flow = making_a_change.run_at_make()

    assert flow.model.placed
    assert [kinds_in(repr(asked)) for asked in flow.model.placed] == [[]] * len(flow.model.placed)
