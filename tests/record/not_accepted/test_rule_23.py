"""Rule 23: a secret never appears in the record. A client's reason for not accepting that holds a
secret's shape is refused by the record's own screen, as an answer's reason is, and the refusal
names the shape, never the reason."""

import pytest

from sds.record.errors import SecretInEntryError
from sds.record.secret_samples import SECRET_SAMPLES
from tests.record.not_accepted.conftest import REASON, not_accepted_of


@pytest.mark.parametrize("number", range(len(SECRET_SAMPLES)))
def test_rule_23_a_reason_shaped_like_a_secret_is_refused(either, work, number):
    shape, value = SECRET_SAMPLES[number]
    with pytest.raises(SecretInEntryError) as refused:
        either.add(not_accepted_of(work, f"{REASON} {value}"))
    assert str(refused.value) == f"NotAccepted at Release, round 1 holds a secret's shape: {shape}"
    assert value not in str(refused.value)
    assert either.entries(work) == ()


def test_rule_23_a_reason_with_no_secret_is_kept(either, work):
    entry = not_accepted_of(work)
    either.add(entry)
    assert either.entries(work) == (entry,)
