"""Rule 26, the run and close asks' part: another part that asks to run a command in a launch or
close its network gets back only the answer, which offers no public attribute or method that gives
the landlord credential."""

import pytest

from sds.identity_and_secrets.landlord_launch_run import Close, CloseAnswer, Run, RunAnswer
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL

pytestmark = pytest.mark.usefixtures("launched")


def _offers_no_credential(answer, kind) -> None:
    public = {name for name in dir(answer) if not name.startswith("_")}
    assert set(kind.__dataclass_fields__) == public
    for name in public:
        assert CREDENTIAL not in repr(getattr(answer, name))


def test_rule_26_a_run_answer_offers_nothing_that_gives_the_credential(run):
    answer = run()
    assert answer.answer is Run.FINISHED
    assert set(RunAnswer.__dataclass_fields__) == {
        "answer",
        "exit_code",
        "timed_out",
        "output",
        "output_cut",
        "network",
        "refusal",
        "reason",
    }
    _offers_no_credential(answer, RunAnswer)


def test_rule_26_a_close_answer_offers_nothing_that_gives_the_credential(close):
    answer = close()
    assert answer.answer is Close.CLOSED
    assert set(CloseAnswer.__dataclass_fields__) == {"answer", "refusal", "reason"}
    _offers_no_credential(answer, CloseAnswer)
