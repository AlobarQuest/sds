"""The client's cancel path answers couldn't check, and cancels nothing, when the login checker
names the Warden (D-128): the Warden closes work by their own path, never by the client's."""

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.intake.answers import Taken
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.cancel_my_work import cancel_my_work
from sds.orchestrator.stages import Stage


class NamesTheWarden:
    def check(self, token):
        return TokenAnswer(Checked.WHO_IT_IS, actor=Actor(ActorKind.WARDEN, "the Warden"))


def test_a_login_that_names_the_warden_cancels_nothing(flow, arrival):
    flow.run_to(Stage.MAKE)
    before = list(flow.record.kept)
    answer = cancel_my_work(flow.record, NamesTheWarden(), arrival())
    assert answer.taken is Taken.COULDNT_CHECK
    assert answer.reason == "the login check named someone this path doesn't accept"
    assert flow.record.kept == before
