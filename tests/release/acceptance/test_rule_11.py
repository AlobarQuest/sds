"""Rule 11, the add-an-acceptance path's part: the record names who acted, the person the login
checker names, and never the credential that opened the path (D-132)."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.entries import Accepted, NotAccepted
from sds.release.add_an_acceptance import Acceptance
from tests.decide.conftest import WHO_ANSWERED


@pytest.mark.parametrize("answer", Acceptance)
def test_rule_11_the_answer_names_the_person_the_checker_names(waiting, accept, answer):
    assert accept(answer=answer) == STORED
    [entry] = waiting.of(Accepted) + waiting.of(NotAccepted)
    assert entry.by == WHO_ANSWERED
