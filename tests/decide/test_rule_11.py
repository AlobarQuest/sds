"""Rule 11, an answer's part: an answer names the person at the client who gave it, and nothing
else gives one."""

import pytest

from sds.decide.add_an_answer import add_an_answer
from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.intake.answers import Taken
from sds.orchestrator.entries import Answer, Answered
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION
from tests.decide.conftest import WHO_ANSWERED


def answered(flow, by, stage=Stage.DECIDE):
    return Answered(
        work=flow.work,
        stage=stage,
        round=1,
        by=by,
        at=flow.start,
        number=1,
        fingerprint=fingerprint(VERSION),
        answer=Answer.APPROVE,
    )


@pytest.mark.parametrize("by", ["warden", "instance", "module_actor", "model_actor"])
def test_rule_11_only_a_person_at_the_client_answers(flow, by):
    with pytest.raises(ValueError, match="can't be by"):
        answered(flow, getattr(flow, by))


def test_rule_11_an_answer_names_who_gave_it(flow):
    assert answered(flow, flow.client).by == flow.client


def test_rule_11_the_path_names_the_person_the_login_checker_names(at_decide, answer):
    answer()
    [entry] = at_decide.of(Answered)
    assert entry.by == WHO_ANSWERED


def test_rule_11_a_login_that_isnt_a_person_at_the_client_answers_nothing(at_decide, arrival):
    names_the_warden = TokenAnswer(Checked.WHO_IT_IS, actor=WHO_ANSWERED)
    # An answer that names the Warden, which `TokenAnswer` refuses to make.
    object.__setattr__(names_the_warden, "actor", at_decide.warden)

    class Says:
        def check(self, token):
            return names_the_warden

    found = add_an_answer(at_decide.record, Says(), arrival())
    assert found.taken is Taken.COULDNT_CHECK
    assert at_decide.of(Answered) == []


@pytest.mark.parametrize("stage", [Stage.PROPOSE, Stage.MAKE])
def test_rule_11_an_answer_is_given_at_decide_only(flow, stage):
    with pytest.raises(ValueError, match="Decide"):
        answered(flow, flow.client, stage)
