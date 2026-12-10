"""Rule 23 after the merge: no refused step and no entry holds the footprint reader's text. A
reader's raise is named by its type alone."""

from sds.orchestrator.conveyor import StepKind
from tests.orchestrator.release_part.conftest import Reader
from tests.release.after_the_merge.conftest import AfterTheMerge
from tests.release.conftest import MARKER


class ReaderSaidError(Exception):
    pass


def says_the_marker(member):
    raise ReaderSaidError(f"the footprint holds {MARKER}")


def test_rule_23_a_readers_raise_reaches_no_reason_and_no_entry():
    releasing = AfterTheMerge()
    flow = releasing.to_the_reply()
    flow.release_parts = Reader(says_the_marker)
    step = flow.step()
    assert step.kind is StepKind.REFUSED
    assert MARKER not in step.reason
    assert ReaderSaidError.__name__ in step.reason
    assert all(MARKER not in repr(entry) for entry in flow.record.kept)
