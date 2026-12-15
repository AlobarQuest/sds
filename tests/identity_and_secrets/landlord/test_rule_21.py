"""Rule 21, the landlord caller's part: asking again does no harm.

Each ask sends its own POST and is answered from its own reply, so a retry gets a new token and
the old one expires. The caller keeps no credential between asks: it reads the placed credential
once for each ask, and holds no secret's value once it answers.
"""

from sds.identity_and_secrets.landlord import GitHubToken
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import GITHUB_TOKEN


def test_rule_21_asking_twice_sends_two_posts_each_answered_from_its_own_reply(ask, landlord):
    first, second = ask(), ask()
    assert [sent.method for sent in landlord.sent] == ["POST", "POST"]
    assert first.answer is GitHubToken.A_TOKEN
    assert second.answer is GitHubToken.A_TOKEN
    assert first.token is not None and second.token is not None
    assert first.token.reveal() == f"{GITHUB_TOKEN}-1"
    assert second.token.reveal() == f"{GITHUB_TOKEN}-2"


def test_rule_21_the_placed_credential_is_read_once_for_each_ask(ask, placed):
    ask()
    assert placed.reads == 1
    ask()
    assert placed.reads == 2


def test_rule_21_an_ask_after_one_that_got_no_answer_is_sent_again(ask, landlord):
    landlord.raises = TimeoutError("timed out")
    assert ask().answer is GitHubToken.COULDNT_CHECK
    landlord.raises = None
    assert ask().answer is GitHubToken.A_TOKEN
    assert len(landlord.sent) == 2


def test_rule_21_the_caller_holds_no_secrets_value_between_asks(caller, ask):
    ask()
    assert set(vars(caller)) == {
        "_host",
        "_credential",
        "_outbound",
        "_timeout",
        "_permit",
        "_deploy_permit",
        "_set_permit",
        "_place_permit",
        "_start_permit",
        "_remove_permit",
        "_run_permit",
        "_close_permit",
        "_read_permit",
        "_write_permit",
    }
    assert not any(isinstance(held, SecretValue) for held in vars(caller).values())
