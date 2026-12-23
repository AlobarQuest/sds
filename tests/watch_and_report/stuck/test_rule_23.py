"""Rule 23 and rule 30: what arrives from outside stays where it arrived. No stuck line after the
failed health check holds GitHub's words, a refusal's reason, a commit the app reported, or the
landlord's reason."""

import pytest

from sds.identity_and_secrets.landlord_replies import Refusal
from sds.modules.github.revert_answers import Why
from sds.modules.github.write_answers import Why as PutWhy
from tests.watch_and_report.conftest import MARKER, OTHER
from tests.watch_and_report.stuck.conftest import STUCK

OUTSIDE = (MARKER, OTHER, *(each.value for whys in (Why, PutWhy, Refusal) for each in whys))


@pytest.mark.parametrize(("due", "line", "name"), STUCK.values(), ids=STUCK.keys())
def test_rule_23_no_stuck_line_holds_a_replys_words(due, line, name):
    said = due().run().line

    assert not [words for words in OUTSIDE if words in said]
