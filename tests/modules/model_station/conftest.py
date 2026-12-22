"""Made-up allowed commands, one secret's shape built at run time, and fakes for the two adapters:
a sender behind the outbound guard, and a run of the CLI. Nothing here is real or reaches out."""

import json

from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.outbound import Reply as SentReply
from sds.identity_and_secrets.values import SecretValue
from sds.modules.model_station.allowed_commands import AllowedCommand, AllowedCommands
from sds.modules.model_station.anthropic_api import AnthropicApi, Prices
from sds.modules.model_station.claude_subscription import ClaudeSubscription, Ran
from sds.modules.model_station.contract import Conversation, Speaker, Turn

TEST = ("uv", "run", "pytest")
FORMAT = ("uv", "run", "ruff", "format")
ALLOWED = AllowedCommands((AllowedCommand(TEST, paths=False), AllowedCommand(FORMAT, paths=True)))


def secret_shaped() -> str:
    """A GitHub token's shape, built at run time so no file holds one."""
    return "ghp_" + "".join(chr(ord("a") + (n * 7) % 26) for n in range(36))


CONVERSATION = Conversation("Make one change.", (Turn(Speaker.SDS, "Show prices on the menu."),))
MODEL = "claude-sonnet-5-5"
PRICES = Prices(input=300, output=1_500)
USAGE = {"input_tokens": 1_000, "output_tokens": 500}
REPLIED = json.dumps(
    {"content": [{"type": "text", "text": '{"action": "done"}'}], "usage": USAGE}
).encode()
RESULT = json.dumps(
    {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "result": '{"action": "done"}',
        "usage": USAGE,
    }
).encode()


def key():
    return SecretValue(secret_shaped())


class Sender:
    """Keeps each request, and gives `status` and `body`."""

    def __init__(self, status=200, body=REPLIED):
        self.status = status
        self.body = body
        self.sent = []

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        self.sent.append((method, url, dict(headers), body))
        return SentReply(self.status, self.body)


def api(sender, read=key):
    return AnthropicApi(MODEL, PRICES, read, Outbound(sender, sleep=lambda s: None), timeout=10)


class Cli:
    """Keeps each run's arguments, input, environment, and folder, and gives `ran`."""

    def __init__(self, ran=None):
        self.ran = ran or Ran(0, RESULT)
        self.runs = []

    def __call__(self, arguments, given, environment, folder, timeout):
        self.runs.append((tuple(arguments), given, dict(environment), folder))
        return self.ran


def subscription(cli, read=key):
    return ClaudeSubscription(MODEL, read, timeout=10, run=cli)
