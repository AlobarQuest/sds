"""Rule 23: a secret never appears in the record. A setting's value shaped like a secret is refused
by the record's own screen, and the refusal names the shape, never the value."""

from dataclasses import replace

import pytest

from sds.record.errors import SecretInEntryError
from sds.record.secret_samples import SECRET_SAMPLES
from tests.record.settings.conftest import WITH_SETTINGS, proposed_of


@pytest.mark.parametrize("number", range(len(SECRET_SAMPLES)))
def test_rule_23_a_setting_s_value_shaped_like_a_secret_is_refused(either, work, number):
    shape, secret = SECRET_SAMPLES[number]
    first, second = WITH_SETTINGS.settings
    settings = (first, replace(second, value=f"{second.value} {secret}"))
    entry = proposed_of(work, replace(WITH_SETTINGS, settings=settings))
    with pytest.raises(SecretInEntryError) as refused:
        either.add(entry)
    assert refused.value.kinds == (shape,)
    assert secret not in str(refused.value)
    assert either.entries(work) == ()
