"""Rule 23: a secret never appears in the record. A statement item shaped like a secret is refused
by the record's own screen, and the refusal names the shape, never the item."""

from dataclasses import replace

import pytest

from sds.record.errors import SecretInEntryError
from sds.record.secret_samples import SECRET_SAMPLES
from tests.record.made.conftest import CANDIDATE, made_of


@pytest.mark.parametrize("number", range(len(SECRET_SAMPLES)))
@pytest.mark.parametrize("item", range(len(CANDIDATE.statement)))
def test_rule_23_a_statement_item_shaped_like_a_secret_is_refused(either, work, number, item):
    shape, value = SECRET_SAMPLES[number]
    statement = list(CANDIDATE.statement)
    kind, text = statement[item]
    statement[item] = (kind, f"{text} {value}")
    made = made_of(work, replace(CANDIDATE, statement=tuple(statement)))
    with pytest.raises(SecretInEntryError) as refused:
        either.add(made)
    assert str(refused.value) == f"Made at Make, round 1 holds a secret's shape: {shape}"
    assert refused.value.kinds == (shape,)
    assert either.entries(work) == ()
