"""The "add a request" path answers couldn't check, and stores nothing, when the login checker
names the Warden (D-128): a request is a person at the client's."""

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.intake.add_a_request import add_a_request
from sds.intake.answers import Taken
from sds.orchestrator.actors import Actor, ActorKind


class NamesTheWarden:
    def check(self, token):
        return TokenAnswer(Checked.WHO_IT_IS, actor=Actor(ActorKind.WARDEN, "the Warden"))


def test_a_login_that_names_the_warden_stores_no_request(portfolio, work_record, asked):
    request = asked()
    answer = add_a_request(work_record, NamesTheWarden(), portfolio, request)
    assert answer.taken is Taken.COULDNT_CHECK
    assert answer.reason == "the login check named someone this path doesn't accept"
    assert work_record.entries(request.name) == ()
