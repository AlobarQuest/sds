"""The asks on one of the client's running resources, through the hosting: restart an app, and
read an app's or a database's logs. Each body is checked against its contract before use (rule
30), the instance's caller's contract being the authority (`landlord_restart`, `landlord_logs`).

Each is for a name on the asking client's own list alone, on the landlord's own knowledge (rule
18): a restart for one of its apps, logs for one of its apps or databases. Anything else, another
client's resource, a name on no list, or any name for a client the list no longer gives, is the
one refusal, and the hosting is asked nothing.

- A restart asks the hosting to restart the app at most once for each ask id. The journal records
  the ask just before the hosting is asked, and again once it answered started. Asked again with
  that id, a started ask answers started and restarts nothing (rule 21); one left unfinished, by a
  failure or a restart of the landlord, is couldn't check each time, since the hosting may have
  queued it: the caller asks with a new ask id. One client's restarts take turns, so one ask id
  asked twice at once restarts once. An ask id asked again for another app is `400`.
- Logs are the last lines of the container's logs, blank lines at their end left out, as many as
  asked up to the landlord's cap on lines, and the last of those within its cap on bytes
  (`LogsCaps`), whole lines unless one line alone is past it. Their text goes only into the
  reply: never into a log line or the journal (rule 23), since an app's logs may hold a secret.

A restart of an app that's being moved to the landlord's build, or back, is couldn't check, with
nothing recorded (`asks.apps_turn`), so the same ask id can be asked again. Logs are read
meanwhile.

A body not of its ask's contract is `400`. A list, a record, or a hosting that fails is `503`,
with the reason logged.
"""

from collections.abc import Callable, Mapping
from typing import Any, Final

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_logs import (
    LINES_KEY,
    LOGS_ASK_KEYS,
    LOGS_KEY,
    LOGS_PATH,
    READ_STATUS,
    is_a_count,
)
from sds.identity_and_secrets.landlord_replies import RESOURCE, is_a_name
from sds.identity_and_secrets.landlord_restart import (
    ASK_ID_KEY,
    RESTART_KEYS,
    RESTART_PATH,
    RESTARTED_STATUS,
    restart_body,
)
from sds.landlord.answers import MALFORMED, Answer, couldnt_check, refused
from sds.landlord.asks import Landlord, apps_turn
from sds.landlord.clients import NOBODYS, Client, ListError
from sds.landlord.journal import JournalError
from sds.landlord.vendors import VendorFailed

UNFINISHED: Final = "a restart of this ask id was left unfinished: the hosting may have queued it"

type _Act = Callable[[Landlord, str, Client, Mapping[str, Any]], Answer]


def answer_hosting_ask(landlord: Landlord, path: str, client: str, body: bytes) -> Answer:
    """The answer to `client`'s ask at `path`, one of `HOSTING_ASKS`, with `body`."""
    keys, act = HOSTING_ASKS[path]
    given = object_from(body) or {}
    resource = given.get(RESOURCE)
    if set(given) != keys or not is_a_name(resource):
        return Answer(MALFORMED)
    try:
        if path == RESTART_PATH:
            with apps_turn(landlord, client, resource) as listed:
                return act(landlord, client, listed, given)
        listed = landlord.clients.read().get(client, NOBODYS)
        return act(landlord, client, listed, given)
    except (ListError, JournalError, VendorFailed) as error:
        # Not swallowed: couldn't check is answered 503, and its reason, which holds no secret
        # and never the logs' text, goes to the log line.
        return couldnt_check(resource, str(error))


def _restart(landlord: Landlord, name: str, client: Client, given: Mapping[str, Any]) -> Answer:
    resource, ask_id = given[RESOURCE], given[ASK_ID_KEY]
    if not is_a_name(ask_id):
        return Answer(MALFORMED, resource=resource)
    app = client.apps.get(resource)
    if app is None:
        return refused(resource)
    started = Answer(RESTARTED_STATUS, dict(restart_body(resource, ask_id)), resource)
    journal = landlord.launches.journal
    with landlord.launches.lock(f"restarts {name}"):
        asked = journal.read_restart(name, ask_id)
        if asked is not None:
            if asked[0] != resource:
                return Answer(MALFORMED, resource=resource)
            return started if asked[1] else couldnt_check(resource, UNFINISHED)
        journal.write_restart(name, ask_id, resource, started=False)
        landlord.hosting.restart(app)
        journal.write_restart(name, ask_id, resource, started=True)
    return started


def _logs(landlord: Landlord, name: str, client: Client, given: Mapping[str, Any]) -> Answer:
    resource, asked = given[RESOURCE], given[LINES_KEY]
    if not is_a_count(asked):
        return Answer(MALFORMED, resource=resource)
    caps = landlord.logs_caps
    lines = min(asked, caps.most_lines)
    if resource in client.apps:
        text = landlord.hosting.app_logs(client.apps[resource], lines)
    elif resource in client.databases:
        text = landlord.hosting.database_logs(client.databases[resource], lines)
    else:
        return refused(resource)
    body = {RESOURCE: resource, LOGS_KEY: last_of(text, lines, caps.most_bytes)}
    return Answer(READ_STATUS, body, resource)


def last_of(text: str, lines: int, most_bytes: int) -> str:
    """The last `lines` of `text`, blank lines at its end left out, and the last of those within
    `most_bytes` bytes as UTF-8: whole lines, unless the last line alone is past it, when its end.
    Text UTF-8 can't encode is replaced, and a character the cut splits is left out."""
    kept = [line.encode(errors="replace") for line in text.rstrip("\r\n").splitlines()[-lines:]]
    size = sum(len(line) + 1 for line in kept) - 1
    while len(kept) > 1 and size > most_bytes:
        size -= len(kept.pop(0)) + 1
    return b"\n".join(kept)[-most_bytes:].decode(errors="ignore")


HOSTING_ASKS: Final[dict[str, tuple[frozenset[str], _Act]]] = {
    RESTART_PATH: (RESTART_KEYS, _restart),
    LOGS_PATH: (LOGS_ASK_KEYS, _logs),
}
