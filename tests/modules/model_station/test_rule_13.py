"""Rule 13, the model station's part: a model never holds a secret. What each adapter gives the
model to read never holds the credential that the adapter sends with it."""

from tests.modules.model_station.conftest import (
    CONVERSATION,
    Cli,
    Sender,
    api,
    secret_shaped,
    subscription,
)


def test_rule_13_the_api_is_sent_the_conversation_without_the_key():
    sender = Sender()
    api(sender).send(CONVERSATION)
    [(_, _, _, body)] = sender.sent
    assert CONVERSATION.turns[0].text.encode() in body
    assert secret_shaped().encode() not in body


def test_rule_13_the_cli_is_given_the_conversation_without_the_token():
    cli = Cli()
    subscription(cli).send(CONVERSATION)
    [(arguments, given, _, _)] = cli.runs
    assert CONVERSATION.turns[0].text.encode() in given
    assert secret_shaped() not in f"{arguments!r} {given!r}"
