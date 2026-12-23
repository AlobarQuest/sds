"""Rule 23: a secret never appears in the record or a log. A value given where a name belongs is
refused, and what the command says doesn't repeat it."""

import pytest

from sds.identity_and_secrets.inventory import RECORD_PASSWORD
from sds.instance.report_exposure import REFUSED
from sds.record.secret_samples import SECRET_SAMPLES

SHAPED = SECRET_SAMPLES[1][1]


@pytest.mark.parametrize("given", ["a_name_the_inventory_doesnt_hold", SHAPED])
def test_rule_23_a_name_the_inventory_doesnt_hold_is_refused_and_not_repeated(report, parts, given):
    done = report(given)

    assert done.code == REFUSED and given not in done.said
    assert parts.record.kept == []


def test_rule_23_a_value_given_as_the_wardens_name_is_refused_and_not_repeated(report, parts):
    done = report(RECORD_PASSWORD, by=SHAPED)

    assert done.code == REFUSED and SHAPED not in done.said
    assert parts.record.kept == []
