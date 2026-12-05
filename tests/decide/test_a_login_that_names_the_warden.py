"""The client's answer path answers couldn't check, and adds nothing, when the login checker names
the Warden (D-128): only the client answers the client's work (rule 7)."""

from sds.decide.add_an_answer import add_an_answer
from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.intake.answers import Taken
from sds.orchestrator.actors import Actor, ActorKind


class NamesTheWarden:
    def check(self, token):
        return TokenAnswer(Checked.WHO_IT_IS, actor=Actor(ActorKind.WARDEN, "the Warden"))


def test_a_login_that_names_the_warden_answers_nothing(flow, at_decide, arrival):
    before = list(flow.record.kept)
    answer = add_an_answer(flow.record, NamesTheWarden(), arrival())
    assert answer.taken is Taken.COULDNT_CHECK
    assert answer.reason == "the login check named someone this path doesn't accept"
    assert flow.record.kept == before
