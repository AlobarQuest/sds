"""Rule 27 with the health read before the merge: whatever the read answered, the write that
follows puts this round's exact candidate, the one Verify checked, at the base Verify saw."""

import pytest

from sds.modules.github import put_call
from sds.orchestrator.calls import ModuleCall
from tests.release.conftest import BASE, COMMIT
from tests.release.health_before.conftest import FAILED, PASSED, Before


@pytest.mark.parametrize("answer", [PASSED, FAILED], ids=["passed", "failed"])
def test_rule_27_the_write_after_the_read_puts_this_rounds_exact_candidate(answer):
    returned = Before().health(answer).run()
    assert isinstance(returned.call, ModuleCall)
    assert put_call.asked(returned.call.ask) == (COMMIT, BASE)
