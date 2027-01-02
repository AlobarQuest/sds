"""The asks named by a resource, each checked against its contract before use (rule 30), the
instance's caller's contract being the authority (`sds.identity_and_secrets.landlord*`). The launch
asks are in `launch_asks`.

- `GITHUB_TOKEN_PATH` `{resource}`: `200` `{token, repository, expires_at}`, a token for the one
  repository the name stands for.
- `DEPLOY_PATH` `{resource, commit}`: `202` with the ask echoed, once the deploy has started. A
  commit not on the branch the hosting deploys the app from is refused, `commit_not_on_branch`,
  and nothing is deployed (`on_branch`). For an app the landlord builds itself (`app_sources`), the
  commit's image is built first, and the deploy has started once the app runs that image, healthy
  (`app_images`); a build that failed, or one that needs BuildKit, is refused, `build_failed`, and
  nothing is changed in the hosting. Such deploys go by the order they came in, before any check.
  With no build limits set (`MigrationSettings`), it's couldn't check. An app the hosting builds is
  pinned to the commit and started there.
- `SET_PATH` `{resource, name, value}`: `200` `{resource, name}`, the value never echoed.
- `PLACE_PATH` `{resource, name, value}`: `200` `{resource, name}`, the value placed in the app's
  container as a read-only file (`place_secret`), and never echoed.

A body not of its ask's contract is `400`. A name not on the asking client's own list, of the kind
the ask needs, with what the landlord created for it (`created`), is the one refusal, `403` (rule
18). An ask that would change an app while it's moved to the landlord's build, or back
(`build_moves`), is couldn't check: which application it should reach isn't settled until then, and
asked again after, it reaches the right one. So is a place, whose file would be left behind in a
container that's stopped, and so are a restart (`hosting_asks`) and a migration (`migrations`). A
list or a record that can't be read, or a vendor that fails (`VendorFailed`), is `503`, never
started, set, or a token. Asking again is safe (rule 21): each ask asks its vendor again for the
same thing.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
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
from sds.identity_and_secrets.landlord_place import PLACE_PATH
from sds.identity_and_secrets.landlord_replies import RESOURCE, Refusal, is_a_name
from sds.identity_and_secrets.landlord_set import (
    NAME_KEY,
    SET_PATH,
    SET_STATUS,
    VALUE_KEY,
    is_a_value,
    is_a_variable_name,
    set_echo,
)
from sds.identity_and_secrets.secret_ages import ROTATION_AGE
from sds.landlord.answers import (
    COULDNT_CHECK,
    MALFORMED,
    Answer,
    couldnt_check,
    refused,
    refused_as,
)
from sds.landlord.app_images import deploy_own
from sds.landlord.app_sources import own_app
from sds.landlord.backup_settings import Backups
from sds.landlord.build_moves import at_rest
from sds.landlord.client_list import ClientList
from sds.landlord.clients import NOBODYS, Client, ListError
from sds.landlord.coolify_version import CoolifysVersion
from sds.landlord.health_checks import HealthChecks
from sds.landlord.heartbeat import Heartbeat
from sds.landlord.hold_moves import MoveHolder
from sds.landlord.journal import JournalError
from sds.landlord.launches import Launches
from sds.landlord.on_branch import on_branch
from sds.landlord.pace import Pace
from sds.landlord.place_secret import is_placeable, place
from sds.landlord.proxy_off import ProxyOff
from sds.landlord.running_release import RunningRelease
from sds.landlord.settings import LogsCaps, MigrationSettings
from sds.landlord.state_copy import StateCopies
from sds.landlord.vendors import BuildFailed, Hosting, TokenIssuer, VendorFailed

NO_LIMITS: Final = "the landlord builds the app's image, and has no build limits set"


@dataclass(frozen=True)
class Landlord:
    """What the asks are served from: the clients' list, the hashes' path, the vendors, the
    launches, the caps on a read of logs, what was found of Coolify's version, the public names
    served on this server that SDS's own containers call, what a backup needs, none when backups
    aren't set, the limits on a build and on a migration's run, none when they aren't set, and how a
    deploy waits. The health checks, the heartbeat, and the copies of its own state are its health's
    alone, with the age past which a client's credential is raised, and the hold of the moves'
    networks and the proxy's place off the landlord networks, which its schedules do too. The check
    of the running release is for its schedule. No ask reads any of them."""

    clients: ClientList
    hashes: Path
    tokens: TokenIssuer
    hosting: Hosting
    launches: Launches
    logs_caps: LogsCaps
    coolifys_version: CoolifysVersion
    served_here: tuple[str, ...]
    checks: HealthChecks
    heartbeat: Heartbeat
    running_release: RunningRelease
    moves: MoveHolder
    proxy_off: ProxyOff
    backups: Backups | None = None
    migrations: MigrationSettings | None = None
    pace: Pace = Pace()
    state_copies: StateCopies | None = None
    credential_age: timedelta = ROTATION_AGE


@dataclass(frozen=True)
class _Ask:
    keys: frozenset[str]
    shaped: Callable[[dict[str, str]], bool]
    act: Callable[[Landlord, str, Client, dict[str, str], int], Answer]
    """Its last is the ask's place in the order the asks came in (`Launches.next_place`)."""


def _github_token(
    landlord: Landlord, name: str, client: Client, ask: dict[str, str], in_order: int
) -> Answer:
    resource = ask[RESOURCE]
    repository = client.repositories.get(resource)
    if repository is None:
        return refused(resource)
    issued = landlord.tokens.token_for(repository)
    body: dict[str, object] = {
        TOKEN: issued.token.reveal(),
        REPOSITORY: repository.full_name,
        EXPIRES_AT: issued.expires_at.isoformat(),
    }
    return Answer(TOKEN_STATUS, body, resource)


@contextmanager
def apps_turn(landlord: Landlord, name: str, app: str) -> Iterator[Client]:
    """The client `name`, as listed once its app named `app` is known to be at rest, and kept so
    while the ask goes on (`build_moves`). A name that isn't an app of its is for the ask to
    refuse."""
    client = landlord.clients.read().get(name, NOBODYS)
    if app not in client.apps:
        yield client
        return
    with at_rest(landlord.launches.journal, name, app):
        # Read again: the app's move may have ended since.
        yield landlord.clients.read().get(name, NOBODYS)


def _deploy(
    landlord: Landlord, name: str, client: Client, ask: dict[str, str], in_order: int
) -> Answer:
    resource, commit = ask[RESOURCE], ask[COMMIT_KEY]
    app = client.apps.get(resource)
    if app is None:
        return refused(resource)
    launches, hosting = landlord.launches, landlord.hosting
    own = own_app(launches.journal, name, resource)
    if own is not None and landlord.migrations is None:
        return couldnt_check(resource, NO_LIMITS)
    deployed_from = hosting.app_branch(app) if own is None else own.source.deployed_from
    checked = on_branch(launches.code, client, deployed_from, resource, commit)
    if isinstance(checked, Answer):
        return checked
    if own is None or landlord.migrations is None:
        hosting.deploy(app, commit)
    else:
        limits, pace = landlord.migrations, landlord.pace
        deploy_own(launches, hosting, limits, client, own, checked, commit, pace, in_order)
    return Answer(STARTED_STATUS, dict(deploy_body(resource, commit)), resource)


def _set(
    landlord: Landlord, name: str, client: Client, ask: dict[str, str], in_order: int
) -> Answer:
    resource, variable = ask[RESOURCE], ask[NAME_KEY]
    app = client.apps.get(resource)
    if app is None:
        return refused(resource)
    landlord.hosting.set_variable(app, variable, ask[VALUE_KEY])
    return Answer(SET_STATUS, dict(set_echo(resource, variable)), resource)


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
    PLACE_PATH: _Ask(
        frozenset({RESOURCE, NAME_KEY, VALUE_KEY}),
        is_placeable,
        lambda landlord, name, client, ask, _: place(landlord.launches, client, ask),
    ),
}


def answer_ask(landlord: Landlord, path: str, client: str, body: bytes) -> Answer:
    """The answer to `client`'s ask at `path`, one of `ASKS`, with `body`."""
    # Before anything that can hold it up, so a later ask never has an earlier place.
    in_order = landlord.launches.next_place()
    ask = ASKS[path]
    given = object_from(body)
    if given is None or set(given) != ask.keys or not is_a_name(given[RESOURCE]):
        return Answer(MALFORMED)
    checked = {key: value for key, value in given.items() if isinstance(value, str)}
    if len(checked) != len(given) or not ask.shaped(checked):
        return Answer(MALFORMED, resource=checked[RESOURCE])
    try:
        with apps_turn(landlord, client, checked[RESOURCE]) as listed:
            return ask.act(landlord, client, listed, checked, in_order)
    except BuildFailed:
        # Not swallowed: the refusal says it, and the log line with it. Docker's own words for why
        # can quote the member's code, so they go nowhere.
        return refused_as(checked[RESOURCE], Refusal.BUILD_FAILED)
    except (ListError, JournalError, VendorFailed) as error:
        # Not swallowed: couldn't check is answered 503, and its reason, which holds no secret,
        # goes to the log line.
        return Answer(COULDNT_CHECK, resource=checked[RESOURCE], reason=str(error))
