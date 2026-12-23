"""Rule 23, onboarding's branch: the token goes only into the Authorization header, and reaches no
reason."""

from sds.identity_and_secrets.outbound import Reply
from tests.modules.github.onboarding_branch.conftest import COMMIT, REFS


def test_rule_23_the_push_sends_the_token_in_its_header_alone(brancher, github, made):
    github.on(REFS, Reply(403, made.TOKEN.encode()))
    answer = brancher.push(COMMIT)
    assert made.TOKEN not in answer.reason
    assert made.TOKEN not in repr(brancher)
    for sent in github.sent:
        assert sent.headers["Authorization"] == f"Bearer {made.TOKEN}"
        assert made.TOKEN not in sent.url
        assert made.TOKEN.encode() not in (sent.body or b"")
