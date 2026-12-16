"""The three asks, each checked against its contract before use (rule 30), the instance's caller's
contract being the authority (`sds.identity_and_secrets.landlord*`):

- `GITHUB_TOKEN_PATH` `{resource}`: `200` `{token, repository, expires_at}`, a token for the one
  repository the name stands for.
- `DEPLOY_PATH` `{resource, commit}`: `202` with the ask echoed, once the deploy has started.
- `SET_PATH` `{resource, name, value}`: `200` `{resource, name}`, the value never echoed.

A body not of its ask's contract is `400`. A name not on the asking client's own list, of the kind
the ask needs, is the one refusal, `403` (rule 18). A list that can't be read, or a vendor that
fails (`VendorFailed`), is `503`, never started, set, or a token. Asking again is safe (rule 21):
each ask asks its vendor again for the same thing.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord import (
    EXPIRES_AT,
    GITHUB_TOKEN_PATH,
    REPOSITORY,
    TOKEN,
    TOKEN_STATUS,
)
from sds.identity_and_secrets.landlord_deploy import (
    COMMIT_KEY,
    DEPLOY_PATH,
    STARTED_STATUS,
    deploy_body,
    is_a_commit,
)
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    Refusal,
    is_a_name,
)
from sds.identity_and_secrets.landlord_set import (
    NAME_KEY,
    SET_PATH,
    SET_STATUS,
    VALUE_KEY,
    is_a_value,
    is_a_variable_name,
    set_echo,
)
from sds.landlord.clients import Client, ListError, read_clients
from sds.landlord.vendors import Hosting, TokenIssuer, VendorFailed

MALFORMED: Final = 400
COULDNT_CHECK: Final = 503


@dataclass(frozen=True)
class Landlord:
    """What the asks are served from: the list's and the hashes' paths, and the two vendors."""

    clients: Path
    hashes: Path
    tokens: TokenIssuer
    hosting: Hosting


@dataclass(frozen=True)
class Answer:
    """An ask's status and JSON body, if any, and what its log line says: the resource asked for,
    and the reason for a 503. None of it holds a secret but a token's body, which isn't logged."""

    status: int
    body: dict[str, object] | None = None
    resource: str | None = None
    reason: str = ""


@dataclass(frozen=True)
class _Ask:
    keys: frozenset[str]
    shaped: Callable[[dict[str, str]], bool]
    act: Callable[[Landlord, Client, dict[str, str]], Answer]


def _refused(resource: str) -> Answer:
    return Answer(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value}, resource)


def _github_token(landlord: Landlord, client: Client, ask: dict[str, str]) -> Answer:
    resource = ask[RESOURCE]
    repository = client.repositories.get(resource)
    if repository is None:
        return _refused(resource)
    issued = landlord.tokens.token_for(repository)
    body: dict[str, object] = {
        TOKEN: issued.token.reveal(),
        REPOSITORY: repository.full_name,
        EXPIRES_AT: issued.expires_at.isoformat(),
    }
    return Answer(TOKEN_STATUS, body, resource)


def _deploy(landlord: Landlord, client: Client, ask: dict[str, str]) -> Answer:
    resource, commit = ask[RESOURCE], ask[COMMIT_KEY]
    app = client.apps.get(resource)
    if app is None:
        return _refused(resource)
    landlord.hosting.deploy(app, commit)
    return Answer(STARTED_STATUS, dict(deploy_body(resource, commit)), resource)


def _set(landlord: Landlord, client: Client, ask: dict[str, str]) -> Answer:
    resource, name = ask[RESOURCE], ask[NAME_KEY]
    app = client.apps.get(resource)
    if app is None:
        return _refused(resource)
    landlord.hosting.set_variable(app, name, ask[VALUE_KEY])
    return Answer(SET_STATUS, dict(set_echo(resource, name)), resource)


ASKS: Final = {
    GITHUB_TOKEN_PATH: _Ask(frozenset({RESOURCE}), lambda ask: True, _github_token),
    DEPLOY_PATH: _Ask(
        frozenset({RESOURCE, COMMIT_KEY}), lambda ask: is_a_commit(ask[COMMIT_KEY]), _deploy
    ),
    SET_PATH: _Ask(
        frozenset({RESOURCE, NAME_KEY, VALUE_KEY}),
        lambda ask: is_a_variable_name(ask[NAME_KEY]) and is_a_value(ask[VALUE_KEY]),
        _set,
    ),
}
NOBODYS: Final = Client(repositories={}, apps={})


def answer_ask(landlord: Landlord, path: str, client: str, body: bytes) -> Answer:
    """The answer to `client`'s ask at `path`, one of `ASKS`, with `body`."""
    ask = ASKS[path]
    given = object_from(body)
    if given is None or set(given) != ask.keys or not is_a_name(given[RESOURCE]):
        return Answer(MALFORMED)
    checked = {key: value for key, value in given.items() if isinstance(value, str)}
    if len(checked) != len(given) or not ask.shaped(checked):
        return Answer(MALFORMED, resource=checked[RESOURCE])
    try:
        clients = read_clients(landlord.clients)
        return ask.act(landlord, clients.get(client, NOBODYS), checked)
    except (ListError, VendorFailed) as error:
        # Not swallowed: couldn't check is answered 503, and its reason, which holds no secret,
        # goes to the log line.
        return Answer(COULDNT_CHECK, resource=checked[RESOURCE], reason=str(error))
