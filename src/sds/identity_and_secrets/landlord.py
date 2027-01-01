"""The landlord caller, part of the secret store module (D-130): the one part that reads the
instance's landlord credential and makes the landlord's asks. Another part asks it for what it
needs and gets back only that. Each ask gives the guard a permit for its own path alone.

The credential is good only at the landlord (D-126). It's read from where it's placed at each ask,
and no copy is kept between asks; it goes only into the Authorization header, through the outbound
guard, and is scrubbed from every reason (rule 23).

What every ask shares, the name it's for and the landlord's one refusal, is stated in
`landlord_replies`; the deploy ask's contract is in `landlord_deploy`, the set ask's in
`landlord_set`, the launch's start and remove asks' in `landlord_launch`, its run and close asks'
in `landlord_launch_run`, its read-out ask's in `landlord_launch_read`, its write ask's in
`landlord_launch_write`, and the ask to place one secret value in a container in
`landlord_place`. The landlord's contract for a short-lived GitHub token, stated here once:

- The ask: one `POST` to `GITHUB_TOKEN_PATH` on the landlord's host, with the body
  `{"resource": "<name>"}` and nothing else. The name is the landlord's for one of the client's
  repositories. The guard never sends a POST twice; asking again is the caller's choice and is
  safe: the landlord gives a new token, and the old one expires (rule 21).
- `200`: exactly `{"token", "repository", "expires_at"}`. The token is text of printable ASCII,
  at most `LONGEST_TOKEN` characters; the repository is `owner/name`; the expiry is ISO 8601 with
  a zone, after the time asked and no more than `LONGEST_LIFETIME` after it.
- `403`: the landlord's one refusal.
- Anything else couldn't check: another status, another body, or a token for a repository other
  than the one the caller expects the name to stand for (rule 30). The landlord's text never
  reaches a reason.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import Enum
from time import monotonic
from typing import Final, NoReturn

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_deploy import (
    DEPLOY_PATH,
    DEPLOY_TIMEOUT,
    Deploy,
    DeployAnswer,
    couldnt_deploy,
    deploy_answer_from,
    deploy_body,
    deploy_permit_for,
    is_a_commit,
)
from sds.identity_and_secrets.landlord_launch import (
    REMOVE_PATH,
    START_PATH,
    START_TIMEOUT,
    Remove,
    RemoveAnswer,
    Start,
    StartAnswer,
    StartAsk,
    couldnt_remove,
    couldnt_start,
    remove_answer_from,
    remove_body,
    remove_permit_for,
    start_answer_from,
    start_permit_for,
)
from sds.identity_and_secrets.landlord_launch_read import (
    READ_PATH,
    ReadAnswer,
    ReadOut,
    Unwritable,
    couldnt_read,
    read_answer_from,
    read_permit_for,
)
from sds.identity_and_secrets.landlord_launch_run import (
    CLOSE_PATH,
    RUN_PATH,
    Close,
    CloseAnswer,
    Run,
    RunAnswer,
    RunAsk,
    checked_command,
    close_answer_from,
    close_permit_for,
    couldnt_close,
    couldnt_run,
    launch_body,
    run_answer_from,
    run_permit_for,
)
from sds.identity_and_secrets.landlord_launch_write import (
    WRITE_PATH,
    Write,
    WriteAnswer,
    WriteAsk,
    checked_files,
    couldnt_write,
    write_answer_from,
    write_permit_for,
)
from sds.identity_and_secrets.landlord_place import (
    PLACE_PATH,
    Place,
    PlaceAnswer,
    check_secret,
    couldnt_place,
    place_answer_from,
    place_body,
    place_permit_for,
)
from sds.identity_and_secrets.landlord_replies import (
    EXPIRES_AT,
    HEADERS,
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    RESOURCE_NAME,
    Refusal,
    is_a_name,
    is_the_refusal,
    read_credential,
    send_ask,
    zoned_time,
)
from sds.identity_and_secrets.landlord_set import (
    SET_PATH,
    SetAnswer,
    SetVariable,
    check_variable,
    couldnt_set,
    set_answer_from,
    set_body,
    set_permit_for,
)
from sds.identity_and_secrets.outbound import (
    Outbound,
    Permit,
    Reply,
    seconds,
)
from sds.identity_and_secrets.placed_file import CredentialAnswer, PlacedCredential
from sds.identity_and_secrets.private_hosts import is_a_private_name
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.modules.github.branch_writer import Change, Written

# The names the asks share are at home in `landlord_replies`, and the placed source's contract in
# `placed_file`; they're given here too, so a part that asks for a token imports the token ask's
# whole contract from one place.
__all__ = [
    "EXPIRES_AT",
    "GITHUB_TOKEN_PATH",
    "HEADERS",
    "LONGEST_LIFETIME",
    "LONGEST_TOKEN",
    "REFUSED_KEY",
    "REFUSED_STATUS",
    "REPOSITORY",
    "RESOURCE",
    "RESOURCE_NAME",
    "TOKEN",
    "TOKEN_STATUS",
    "CredentialAnswer",
    "GitHubToken",
    "GitHubTokenAnswer",
    "LandlordCaller",
    "PlacedCredential",
    "Refusal",
    "permit_for",
]

GITHUB_TOKEN_PATH: Final = "/v1/github-token"
TOKEN_STATUS: Final = 200
TOKEN: Final = "token"
REPOSITORY: Final = "repository"
TOKEN_CHARACTERS: Final = re.compile(r"[\x21-\x7e]+")
# GitHub's installation tokens are stateless JWTs since its 2026-10-02 rollout: about 520
# characters, and longer as what they hold grows. The bound keeps a reply finite; it isn't the
# token's shape.
LONGEST_TOKEN: Final = 2048
# GitHub's installation token lasts an hour; five minutes more allows for clocks that differ.
LONGEST_LIFETIME: Final = timedelta(minutes=65)


class GitHubToken(Enum):
    A_TOKEN = "a token"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare it with `is`")


@dataclass(frozen=True)
class GitHubTokenAnswer:
    """A token gives the token, its repository, and its expiry; refused gives the refusal;
    couldn't check gives a reason. Each gives nothing else."""

    answer: GitHubToken
    token: SecretValue | None = None
    repository: str | None = None
    expires_at: datetime | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, GitHubToken) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `GitHubToken`, and its reason is text")
        complete = (
            isinstance(self.token, SecretValue)
            and isinstance(self.repository, str)
            and bool(self.repository.strip())
            and isinstance(self.expires_at, datetime)
            and self.expires_at.utcoffset() is not None
        )
        given = (self.token, self.repository, self.expires_at) != (None, None, None)
        if (complete if self.answer is GitHubToken.A_TOKEN else given) is not (
            self.answer is GitHubToken.A_TOKEN
        ):
            raise ValueError("only a token gives a token, its repository, and a zoned expiry")
        if (self.answer is GitHubToken.REFUSED) is not isinstance(self.refusal, Refusal):
            raise ValueError("refused gives a refusal; the other answers give none")
        if self.refusal is not None and self.answer is not GitHubToken.REFUSED:
            raise ValueError("only refused gives a refusal")
        if (self.answer is GitHubToken.COULDNT_CHECK) is (not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; the other answers give none")

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare its `answer` with `is`")


def permit_for(host: str) -> Permit:
    def permit(method: str, asked_host: str, path: str) -> bool:
        return method == "POST" and asked_host == host and path == GITHUB_TOKEN_PATH

    return permit


class LandlordCaller:
    def __init__(
        self, host: str, credential: PlacedCredential, outbound: Outbound, *, timeout: float
    ) -> None:
        if not is_a_private_name(host):
            raise ValueError("the landlord's host is its container's name, with no port")
        if not callable(getattr(credential, "read", None)):
            raise ValueError("a caller takes where its credential is placed, as a source")
        if not isinstance(outbound, Outbound):
            raise ValueError("a caller sends through the outbound guard")
        self._host = host
        self._credential = credential
        self._outbound = outbound
        self._timeout = seconds(timeout)
        self._permit = permit_for(host)
        self._deploy_permit = deploy_permit_for(host)
        self._set_permit = set_permit_for(host)
        self._place_permit = place_permit_for(host)
        self._start_permit = start_permit_for(host)
        self._remove_permit = remove_permit_for(host)
        self._run_permit = run_permit_for(host)
        self._close_permit = close_permit_for(host)
        self._read_permit = read_permit_for(host)
        self._write_permit = write_permit_for(host)

    def __repr__(self) -> str:
        return f"LandlordCaller({self._host})"

    def github_token(self, resource: str, expected: str, now: datetime) -> GitHubTokenAnswer:
        """A short-lived GitHub token for the repository the landlord names `resource`, which the
        caller expects is `expected` (`owner/name`, never sent), checked against `now`."""
        if not isinstance(expected, str) or not expected.strip():
            raise ValueError("an expected repository is text, as owner/name")
        if not isinstance(now, datetime) or now.utcoffset() is None:
            raise ValueError("the time asked is a datetime with a zone")
        if not is_a_name(resource):
            return GitHubTokenAnswer(GitHubToken.REFUSED, refusal=Refusal.NOT_A_NAME)
        credential = read_credential(self._credential)
        if isinstance(credential, str):
            return _couldnt(credential)
        reply = self._send(GITHUB_TOKEN_PATH, self._permit, credential, {RESOURCE: resource})
        answer = _couldnt(reply) if isinstance(reply, str) else _token_answer(reply, expected, now)
        return replace(answer, reason=scrub(answer.reason, [credential]))

    def deploy(self, resource: str, commit: str) -> DeployAnswer:
        """Asks the landlord to deploy the client's app it names `resource` at `commit`, 40
        lowercase hex characters. It waits for `DEPLOY_TIMEOUT`, not the caller's timeout. Asking
        again for the same name and commit is safe."""
        if not is_a_commit(commit):
            raise ValueError("a commit is 40 lowercase hex characters")
        if not is_a_name(resource):
            return DeployAnswer(Deploy.REFUSED, refusal=Refusal.NOT_A_NAME)
        credential = read_credential(self._credential)
        if isinstance(credential, str):
            return couldnt_deploy(credential)
        body = deploy_body(resource, commit)
        reply = self._send(DEPLOY_PATH, self._deploy_permit, credential, body, DEPLOY_TIMEOUT)
        if isinstance(reply, str):
            answer = couldnt_deploy(reply)
        else:
            answer = deploy_answer_from(reply.status, reply.body, resource, commit)
        return replace(answer, reason=scrub(answer.reason, [credential]))

    def set_variable(self, resource: str, name: str, value: str) -> SetAnswer:
        """Asks the landlord to set the variable `name` to `value` on the client's app it names
        `resource`. The answer never holds the value. Asking again with the same three is safe."""
        check_variable(name, value)
        if not is_a_name(resource):
            return SetAnswer(SetVariable.REFUSED, refusal=Refusal.NOT_A_NAME)
        credential = read_credential(self._credential)
        if isinstance(credential, str):
            return couldnt_set(credential)
        body = set_body(resource, name, value)
        reply = self._send(SET_PATH, self._set_permit, credential, body)
        if isinstance(reply, str):
            answer = couldnt_set(reply)
        else:
            answer = set_answer_from(reply.status, reply.body, resource, name)
        return replace(answer, reason=scrub(answer.reason, [credential]))

    def place_secret(self, container: str, name: str, value: SecretValue) -> PlaceAnswer:
        """Asks the landlord to place `value` as the secret `name` in the client's container it
        names `container`. Only the secret store module asks this. The answer never holds the
        value. Asking again with the same three is safe."""
        check_secret(name, value)
        if not is_a_name(container):
            return PlaceAnswer(Place.REFUSED, refusal=Refusal.NOT_A_NAME)
        credential = read_credential(self._credential)
        if isinstance(credential, str):
            return couldnt_place(credential)
        if _holds(credential, value.reveal()):
            return couldnt_place("the value asked to be placed holds the landlord credential")
        body = place_body(container, name, value)
        reply = self._send(PLACE_PATH, self._place_permit, credential, body)
        if isinstance(reply, str):
            answer = couldnt_place(reply)
        else:
            answer = place_answer_from(reply.status, reply.body, container, name)
        return replace(answer, reason=scrub(answer.reason, [credential, value]))

    def start_launch(
        self,
        *,
        work: str,
        round: int,
        number: int,
        image: str,
        repository: str,
        commit: str,
        cpu_millicores: int,
        memory_mib: int,
        time_limit_s: int,
        now: datetime,
    ) -> StartAnswer:
        """Asks the landlord to start the launch that `work`, `round`, and `number` name, from
        `image`, with a copy of `commit` of the client's repository it names `repository`, within
        the limits given. The expiry is checked against when the reply came, for an ask at `now`.
        It waits for `START_TIMEOUT`, not the caller's timeout. Asking again for the same launch is
        safe."""
        asked = StartAsk(
            work=work,
            round=round,
            number=number,
            image=image,
            repository=repository,
            commit=commit,
            cpu_millicores=cpu_millicores,
            memory_mib=memory_mib,
            time_limit_s=time_limit_s,
        )
        if not isinstance(now, datetime) or now.utcoffset() is None:
            raise ValueError("the time asked is a datetime with a zone")
        if not is_a_name(repository):
            return StartAnswer(Start.REFUSED, refusal=Refusal.NOT_A_NAME)
        credential = read_credential(self._credential)
        if isinstance(credential, str):
            return couldnt_start(credential)
        # The limit runs from when the launch is made, which can be long after it's asked for.
        sent = monotonic()
        reply = self._send(START_PATH, self._start_permit, credential, asked.body(), START_TIMEOUT)
        replied_at = now + timedelta(seconds=monotonic() - sent)
        if isinstance(reply, str):
            answer = couldnt_start(reply)
        else:
            answer = start_answer_from(reply.status, reply.body, asked, replied_at)
        return replace(answer, reason=scrub(answer.reason, [credential]))

    def remove_launch(self, launch: str) -> RemoveAnswer:
        """Asks the landlord to remove the launch it names `launch`. Asking again is safe."""
        if not is_a_name(launch):
            return RemoveAnswer(Remove.REFUSED, refusal=Refusal.NOT_A_NAME)
        credential = read_credential(self._credential)
        if isinstance(credential, str):
            return couldnt_remove(credential)
        reply = self._send(REMOVE_PATH, self._remove_permit, credential, remove_body(launch))
        if isinstance(reply, str):
            answer = couldnt_remove(reply)
        else:
            answer = remove_answer_from(reply.status, reply.body, launch)
        return replace(answer, reason=scrub(answer.reason, [credential]))

    def run_in_launch(
        self, *, launch: str, step: int, command: Sequence[str], time_limit_s: int
    ) -> RunAnswer:
        """Asks the landlord to run `command`, an argument list it runs with no shell, as step
        `step` of the launch it names `launch`, stopping it when `time_limit_s` passes. Asking again
        for the same launch and step answers that one run, and never runs it again; so a step whose
        output holds the landlord credential is couldn't check each time it's asked, and the caller
        goes on with a new step or removes the launch."""
        asked = RunAsk(
            launch=launch,
            step=step,
            command=checked_command(command),
            time_limit_s=time_limit_s,
        )
        if not is_a_name(launch):
            return RunAnswer(Run.REFUSED, refusal=Refusal.NOT_A_NAME)
        credential = read_credential(self._credential)
        if isinstance(credential, str):
            return couldnt_run(credential)
        reply = self._send(RUN_PATH, self._run_permit, credential, asked.body())
        if isinstance(reply, str):
            answer = couldnt_run(reply)
        else:
            answer = run_answer_from(reply.status, reply.body, asked)
        # The output is kept and passed on, so output that holds the credential is never given.
        if answer.output is not None and _holds(credential, answer.output):
            return couldnt_run("the command's output holds the landlord credential")
        return replace(answer, reason=scrub(answer.reason, [credential]))

    def close_network(self, launch: str) -> CloseAnswer:
        """Asks the landlord to close the network of the launch it names `launch`, for the rest of
        its life; no ask opens it again. Asking again is safe."""
        if not is_a_name(launch):
            return CloseAnswer(Close.REFUSED, refusal=Refusal.NOT_A_NAME)
        credential = read_credential(self._credential)
        if isinstance(credential, str):
            return couldnt_close(credential)
        reply = self._send(CLOSE_PATH, self._close_permit, credential, launch_body(launch))
        if isinstance(reply, str):
            answer = couldnt_close(reply)
        else:
            answer = close_answer_from(reply.status, reply.body, launch)
        return replace(answer, reason=scrub(answer.reason, [credential]))

    def read_out(self, launch: str) -> ReadAnswer:
        """Asks the landlord for the changed files of the launch it names `launch`. Reading changes
        nothing in the launch, so asking again is safe; while a step runs in it, the answer is
        running, and the caller asks again later."""
        if not is_a_name(launch):
            return ReadAnswer(ReadOut.REFUSED, refusal=Refusal.NOT_A_NAME)
        credential = read_credential(self._credential)
        if isinstance(credential, str):
            return couldnt_read(credential)
        reply = self._send(READ_PATH, self._read_permit, credential, launch_body(launch))
        if isinstance(reply, str):
            answer = couldnt_read(reply)
        else:
            answer = read_answer_from(reply.status, reply.body, launch)
        # The files are handed on to be written, so a read that holds the credential anywhere in a
        # path or a file's content is never given.
        if _changes_hold(credential, [*(answer.files or ()), *(answer.unwritable or ())]):
            return couldnt_read("the landlord's files hold the landlord credential")
        return replace(answer, reason=scrub(answer.reason, [credential]))

    def write_files(self, *, launch: str, step: int, files: Sequence[Change]) -> WriteAnswer:
        """Asks the landlord to write `files`, the round writer's changes, as step `step` of the
        launch it names `launch`: all of them, or none. Asking again for the same launch and step
        answers that one act and never does it again; the step is from the same sequence as the
        launch's runs. Files that hold the landlord credential, in a path or a file's content, are
        couldn't check, with nothing sent."""
        asked = WriteAsk(launch=launch, step=step, files=checked_files(files))
        if not is_a_name(launch):
            return WriteAnswer(Write.REFUSED, refusal=Refusal.NOT_A_NAME)
        credential = read_credential(self._credential)
        if isinstance(credential, str):
            return couldnt_write(credential)
        if _changes_hold(credential, asked.files):
            return couldnt_write("the files asked to be written hold the landlord credential")
        reply = self._send(WRITE_PATH, self._write_permit, credential, asked.body())
        if isinstance(reply, str):
            answer = couldnt_write(reply)
        else:
            answer = write_answer_from(reply.status, reply.body, asked)
        return replace(answer, reason=scrub(answer.reason, [credential]))

    def _send(
        self,
        path: str,
        permit: Permit,
        credential: SecretValue,
        body: Mapping[str, object],
        timeout: float | None = None,
    ) -> Reply | str:
        """The landlord's reply to one POST, or the reason there's none to check. It waits for the
        caller's own timeout, unless the ask has its own."""
        waits = self._timeout if timeout is None else timeout
        return send_ask(self._outbound, self._host, path, permit, credential, body, waits)


def _token_answer(reply: Reply, expected: str, now: datetime) -> GitHubTokenAnswer:
    if reply.status == TOKEN_STATUS:
        return _token_from(reply.body, expected, now)
    if reply.status == REFUSED_STATUS:
        return _refusal_from(reply.body)
    return _couldnt(f"the landlord answered {reply.status}, which its contract doesn't name")


def _token_from(body: bytes, expected: str, now: datetime) -> GitHubTokenAnswer:
    parsed = object_from(body)
    if parsed is None or set(parsed) != {TOKEN, REPOSITORY, EXPIRES_AT}:
        return _couldnt("the landlord's token reply doesn't have exactly the contract's keys")
    text = parsed[TOKEN]
    if not isinstance(text, str) or not _is_a_token(text):
        return _couldnt("the landlord's token isn't printable text within the longest length")
    token = SecretValue(text)
    answer = _checked(token, parsed[REPOSITORY], parsed[EXPIRES_AT], expected, now)
    return replace(answer, reason=scrub(answer.reason, [token]))


def _checked(
    token: SecretValue, repository: object, expires_at: object, expected: str, now: datetime
) -> GitHubTokenAnswer:
    if not isinstance(repository, str):
        return _couldnt("the landlord's repository isn't text")
    if repository != expected:
        return _couldnt("the landlord's token is for another repository than the one expected")
    expiry = zoned_time(expires_at)
    if expiry is None:
        return _couldnt("the landlord's expiry isn't an ISO 8601 time with a zone")
    if expiry <= now:
        return _couldnt("the landlord's token expires at or before the time asked")
    if expiry - now > LONGEST_LIFETIME:
        return _couldnt("the landlord's token outlives the contract's longest lifetime")
    return GitHubTokenAnswer(
        GitHubToken.A_TOKEN, token=token, repository=repository, expires_at=expiry
    )


def _refusal_from(body: bytes) -> GitHubTokenAnswer:
    if not is_the_refusal(body):
        return _couldnt("the landlord's 403 reply isn't the contract's one refusal")
    return GitHubTokenAnswer(GitHubToken.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)


def _is_a_token(text: str) -> bool:
    return len(text) <= LONGEST_TOKEN and TOKEN_CHARACTERS.fullmatch(text) is not None


def _holds(credential: SecretValue, *texts: str) -> bool:
    """Whether any of `texts` holds the credential."""
    return any(scrub(text, [credential]) != text for text in texts)


def _changes_hold(credential: SecretValue, changes: Sequence[Change | Unwritable]) -> bool:
    """Whether any of `changes`' paths, or any file's content, holds the credential, as UTF-8
    bytes. An unwritable path's target isn't looked at, since it's never kept."""
    held = credential.reveal().encode()
    return _holds(credential, *(change.path for change in changes)) or any(
        held in change.content for change in changes if isinstance(change, Written)
    )


def _couldnt(reason: str) -> GitHubTokenAnswer:
    return GitHubTokenAnswer(GitHubToken.COULDNT_CHECK, reason=reason)
