"""The model station's adapter for the Warden's Claude subscription, which any instance's setting can
pick (D-170; rules 13, 23, 30, 33).

`ClaudeSubscription(model, token, *, timeout, run=run_the_cli)`: the model, a setting; `token`,
which reads the subscription's token from the store at each send
(`sds.identity_and_secrets.model_secret.ModelSecret`); and the seconds one send may take. A send
runs Claude Code once, headless, at `CLI`, the path the instance's image installs it at, pinned
there by version and checksum (rule 33): `ARGUMENTS`, which print one JSON result, turn every tool
off, load no MCP server, no skill, no command, and no customization, and keep no session. The
conversation goes in on its input, the system text in its argument. It runs in a new, empty folder,
which is also its home, so it reads no settings or memory file, and it's removed after.

The token goes only in the child's environment, as `TOKEN_VARIABLE`, never in its arguments, a log,
or a reason (rule 23); the environment holds nothing else of the instance's. The result is read
strictly (rule 30): exit code 0, and one JSON object, a success that isn't an error, with the
result's text and usage counting its input and output tokens as whole numbers. Its cost is every
token the usage counts. Anything else is couldn't check, in fixed words that never repeat what the
CLI wrote. A send given the most it may cost, in tokens, caps the reply at what's left after the
conversation at its most (`contract.most_input_tokens`), as `MOST_OUTPUT_VARIABLE`, and runs nothing
when that's none.
"""

import json
import subprocess
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from sds.identity_and_secrets.values import SecretValue
from sds.modules.model_station.contract import (
    NO_COST_LEFT,
    Conversation,
    ModelAnswer,
    Said,
    Speaker,
    Turn,
    cost_unread,
    couldnt,
    most_input_tokens,
    whole_number,
)

CLI: Final = "/usr/local/bin/claude"
TOKEN_VARIABLE: Final = "CLAUDE_CODE_OAUTH_TOKEN"
MOST_OUTPUT_VARIABLE: Final = "CLAUDE_CODE_MAX_OUTPUT_TOKENS"
ARGUMENTS: Final = (
    "--print",
    "--output-format",
    "json",
    "--tools",
    "",
    "--strict-mcp-config",
    "--safe-mode",
    "--disable-slash-commands",
    "--no-session-persistence",
)
QUIET: Final = {
    "PATH": "/usr/local/bin:/usr/bin:/bin",
    "DISABLE_AUTOUPDATER": "1",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
}
USAGE: Final = (
    "input_tokens",
    "output_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
)
# The counts a usage must hold; the cache's may be left out.
COUNTED: Final = USAGE[:2]
SAID_BY: Final = {Speaker.SDS: "SDS", Speaker.MODEL: "You"}

NO_TOKEN: Final = "the subscription's token couldn't be read from the store"
DIDNT_FINISH: Final = "Claude Code didn't finish in its time"
DIDNT_RUN: Final = "Claude Code couldn't be run"
FAILED: Final = "Claude Code ended with an exit code that isn't 0"
NOT_A_RESULT: Final = "Claude Code's output isn't one successful result"
NO_USAGE: Final = "Claude Code's result doesn't count its tokens"


@dataclass(frozen=True)
class Ran:
    exit_code: int
    output: bytes


# Runs the arguments, with the input, the environment, the folder, and the seconds it may take.
# Raises `subprocess.TimeoutExpired` past them, and `OSError` when it can't run.
type RunsTheCli = Callable[[Sequence[str], bytes, Mapping[str, str], Path, float], Ran]


def run_the_cli(
    arguments: Sequence[str],
    given: bytes,
    environment: Mapping[str, str],
    folder: Path,
    timeout: float,
) -> Ran:
    done = subprocess.run(
        list(arguments),
        input=given,
        env=dict(environment),
        cwd=folder,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    return Ran(done.returncode, done.stdout)


class ClaudeSubscription:
    def __init__(
        self,
        model: str,
        token: Callable[[], SecretValue | None],
        *,
        timeout: float,
        run: RunsTheCli = run_the_cli,
    ) -> None:
        if type(model) is not str or not model:
            raise ValueError("the model is a name")
        self._model = model
        self._token = token
        self._timeout = timeout
        self._run = run

    def __repr__(self) -> str:
        return f"ClaudeSubscription({self._model})"

    def send(self, conversation: Conversation, /, *, most_cost: int | None = None) -> ModelAnswer:
        most = {}
        if most_cost is not None:
            given = Conversation(
                conversation.system, (Turn(Speaker.SDS, _given(conversation).decode()),)
            )
            output = most_cost - most_input_tokens(given)
            if output < 1:
                return couldnt(NO_COST_LEFT)
            most = {MOST_OUTPUT_VARIABLE: str(output)}
        token = self._token()
        if token is None:
            return couldnt(NO_TOKEN)
        arguments = (
            CLI,
            *ARGUMENTS,
            "--model",
            self._model,
            "--system-prompt",
            conversation.system,
        )
        with tempfile.TemporaryDirectory(prefix="sds-model-") as folder:
            environment = {**QUIET, **most, "HOME": folder, TOKEN_VARIABLE: token.reveal()}
            try:
                ran = self._run(
                    arguments, _given(conversation), environment, Path(folder), self._timeout
                )
            except subprocess.TimeoutExpired:
                # Not swallowed: a send past its time is couldn't check, in fixed words.
                return couldnt(DIDNT_FINISH)
            except OSError:
                # Not swallowed: a CLI that can't run is couldn't check, in fixed words.
                return couldnt(DIDNT_RUN)
        return answer_from(ran)


def _given(conversation: Conversation) -> bytes:
    """The conversation as one text: each turn, said by whom."""
    return "\n\n".join(
        f"{SAID_BY[turn.speaker]}:\n{turn.text}" for turn in conversation.turns
    ).encode()


def answer_from(ran: Ran) -> ModelAnswer:
    """The answer the CLI's run gives: its result's text and cost, or couldn't check."""
    try:
        parsed = json.loads(ran.output)
    except ValueError:
        # Not swallowed: output that isn't JSON is couldn't check, in fixed words.
        parsed = None
    cost = _cost(parsed)
    if ran.exit_code != 0:
        return couldnt(FAILED, cost or 0)
    if cost is None:
        return cost_unread(NO_USAGE)
    if (
        type(parsed) is not dict
        or parsed.get("type") != "result"
        or parsed.get("subtype") != "success"
        or parsed.get("is_error") is not False
        or type(parsed.get("result")) is not str
    ):
        return couldnt(NOT_A_RESULT, cost)
    return ModelAnswer(Said.REPLIED, cost, text=parsed["result"])


def _cost(parsed: object) -> int | None:
    usage = parsed.get("usage") if type(parsed) is dict else None
    if type(usage) is not dict:
        return None
    if any(name not in usage for name in COUNTED):
        return None
    counts = [whole_number(usage.get(name, 0)) for name in USAGE]
    if any(count is None for count in counts):
        return None
    return sum(count for count in counts if count is not None)
