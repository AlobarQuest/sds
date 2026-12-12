"""Rule 23 and rule 30: what arrives from outside stays where it arrived. No stuck line after the
failed health check carries GitHub's words, the refusal's reason, or the landlord's reason."""

import pytest

from sds.identity_and_secrets.landlord_replies import Refusal
from sds.modules.github.revert_answers import Why
from tests.watch_and_report.conftest import HEAD, MARKER
from tests.watch_and_report.stuck.conftest import STUCK

OUTSIDE = (MARKER, HEAD, *(why.value for why in Why), *(refusal.value for refusal in Refusal))


@pytest.mark.parametrize(("due", "name"), STUCK.values(), ids=STUCK.keys())
def test_rule_23_no_stuck_line_carries_a_replys_words(due, name):
    line = due().run().line

    assert not [words for words in OUTSIDE if words in line]
