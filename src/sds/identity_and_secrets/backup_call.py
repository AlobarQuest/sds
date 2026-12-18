"""The landlord's backup of one database as a call: what Release asks the secret store module, and
what it replies (house rule 5; D-171; rules 21, 23, 25, 30).

Release asks for one of the member's databases to be backed up in a module call to
`landlord_replies.MODULE`, whose backup caller makes the ask (`landlord_backup`). A call's ask and a
reply's data are text, so each is a JSON object. The ask holds the `database`, the landlord's name
for it, and the `ask_id`, and nothing else; its keys differ from a restart's, so the module tells
the two apart. The reply holds the same two and the backup's `answer` by its value: for backed up,
the backup's `time`, `size`, `sha256`, and `key`, as the landlord gave them, so the record keeps
them; for refused, the refusal's value as `refused`. The same answer gives the same text.

`ask_id_of` is the one place a backup's ask id is made: from the work's name outside the record
(`work_name`) and the database's, so every ask for that database in the work, the Warden's retries
among them, holds the same one, and the landlord dumps it at most once (rule 21). The landlord keeps
only a stored backup's reply, so an ask id it couldn't check is dumped again whole when asked again.

A reply never holds a couldn't check's reason, which can come from what the landlord said.
`read_reply` is strict (rule 30) and never raises on the reply: text of any other shape, an unknown
answer or refusal, a database or ask id other than the ones asked, and a backup the landlord's
contract wouldn't give, give couldn't check, in fixed words that never repeat the reply (rule 23).
A couldn't check reply gives `COULDNT_BACK_UP`, so the caller has one path for every couldn't check.
"""

import hashlib
from typing import Final

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.identity_and_secrets.landlord_backup import (
    ASK_ID_KEY,
    KEY_KEY,
    SHA256_KEY,
    SIZE_KEY,
    TIME_KEY,
    Backup,
    BackupAnswer,
    backup_answer_from,
    couldnt_back_up,
)
from sds.identity_and_secrets.landlord_replies import (
    ANSWER,
    REFUSED_KEY,
    RESOURCE,
    is_a_name,
    refusal_named,
)
from sds.identity_and_secrets.named import named
from sds.orchestrator.work_name import WorkName

DATABASE: Final = "database"
ASK_KEYS: Final = frozenset({DATABASE, ASK_ID_KEY})
REPLY_KEYS: Final = ASK_KEYS | {ANSWER}
BACKED_UP_KEYS: Final = REPLY_KEYS | {TIME_KEY, SIZE_KEY, SHA256_KEY, KEY_KEY}
WITH_REFUSAL: Final = REPLY_KEYS | {REFUSED_KEY}
# The landlord's own answer to a backup's ask, as its contract writes it, to read a backup back.
BACKED_UP_STATUS: Final = 200

# An ask id is a lowercase DNS label: this prefix and 32 hex characters of a digest.
ASK_ID_PREFIX: Final = "backup-"

COULDNT_BACK_UP: Final = "the secret store module couldn't check the backup"
NOT_AN_OBJECT: Final = "the backup's reply isn't one JSON object with each key named once"
NOT_AN_ANSWER: Final = "the backup's reply doesn't hold a backup's answer"
NOT_ITS_KEYS: Final = "the backup's reply's keys aren't the backup's for its answer"
NOT_ASKED: Final = "the backup's reply is about a database or ask id that wasn't asked"
NOT_A_REFUSAL: Final = "the backup's reply's refusal isn't one the landlord gives"
NOT_A_BACKUP: Final = "the backup's reply doesn't hold a backup the landlord's contract gives"
REASONS: Final = frozenset(
    {
        COULDNT_BACK_UP,
        NOT_AN_OBJECT,
        NOT_AN_ANSWER,
        NOT_ITS_KEYS,
        NOT_ASKED,
        NOT_A_REFUSAL,
        NOT_A_BACKUP,
    }
)


def ask_id_of(work: WorkName, database: str) -> str:
    """The ask id of the work's backup of `database`: the same for each ask the work makes of it.
    `work` is the work's name outside, so a recreated work's ask id is never the old one's."""
    digest = hashlib.sha256(f"{work}\n{database}".encode()).hexdigest()
    return ASK_ID_PREFIX + digest[:32]


def ask(database: str, ask_id: str) -> str:
    """The ask to back up the database the landlord names `database`, once for `ask_id`. A name or
    an ask id that isn't a landlord name is refused with `ValueError`."""
    return compact_text(_asking(database, ask_id))


def asked(text: str) -> tuple[str, str]:
    """The database and ask id an ask names, for the module that's asked. Anything but the shape
    `ask` writes is refused with `ValueError`, which doesn't repeat the ask."""
    body = object_from(text) if type(text) is str else None
    if body is None or set(body) != ASK_KEYS:
        raise ValueError("the ask isn't one JSON object holding a database and an ask id")
    database, ask_id = body[DATABASE], body[ASK_ID_KEY]
    if type(database) is not str or type(ask_id) is not str:
        raise ValueError("the ask's database and ask id aren't text")
    _asking(database, ask_id)
    return database, ask_id


def reply(database: str, ask_id: str, answer: BackupAnswer) -> str:
    """The reply's text for the backup of `database` for `ask_id`. Anything but a backup's answer,
    or a backup of another database, is refused with `ValueError`."""
    if type(answer) is not BackupAnswer:
        raise ValueError("a backup's reply holds a backup's answer")
    written: dict[str, object] = dict(_asking(database, ask_id))
    written[ANSWER] = answer.answer.value
    if answer.backup is not None:
        if answer.backup.resource != database:
            raise ValueError("a backup is of the database asked")
        written |= {
            TIME_KEY: answer.backup.time.isoformat(),
            SIZE_KEY: answer.backup.size,
            SHA256_KEY: answer.backup.sha256,
            KEY_KEY: answer.backup.key,
        }
    if answer.refusal is not None:
        written[REFUSED_KEY] = answer.refusal.value
    return compact_text(written)


def read_reply(text: object, database: str, ask_id: str) -> BackupAnswer:
    """The backup's answer in a reply's text, which is expected to be about `database` and
    `ask_id`. A name or ask id that isn't one is the caller's mistake, refused with `ValueError`."""
    asking = _asking(database, ask_id)
    body = object_from(text) if type(text) is str else None
    if body is None:
        return couldnt_back_up(NOT_AN_OBJECT)
    backup = named(Backup, body.get(ANSWER))
    if backup is None:
        return couldnt_back_up(NOT_AN_ANSWER)
    if set(body) != _keys_of(backup):
        return couldnt_back_up(NOT_ITS_KEYS)
    if {key: body[key] for key in asking} != asking:
        return couldnt_back_up(NOT_ASKED)
    if backup is Backup.BACKED_UP:
        return _backed_up(body, database, ask_id)
    if backup is Backup.REFUSED:
        refusal = refusal_named(body[REFUSED_KEY])
        if refusal is None:
            return couldnt_back_up(NOT_A_REFUSAL)
        return BackupAnswer(Backup.REFUSED, refusal=refusal)
    return couldnt_back_up(COULDNT_BACK_UP)


def _keys_of(backup: Backup) -> frozenset[str]:
    if backup is Backup.BACKED_UP:
        return BACKED_UP_KEYS
    return WITH_REFUSAL if backup is Backup.REFUSED else REPLY_KEYS


def _backed_up(body: dict, database: str, ask_id: str) -> BackupAnswer:
    """The backup, checked as the landlord's own reply is checked: its contract's one reader."""
    landlords = {key: body[key] for key in (TIME_KEY, SIZE_KEY, SHA256_KEY, KEY_KEY)}
    landlords |= {RESOURCE: database, ASK_ID_KEY: ask_id}
    answer = backup_answer_from(
        BACKED_UP_STATUS, compact_text(landlords).encode(), database, ask_id
    )
    if answer.answer is not Backup.BACKED_UP:
        return couldnt_back_up(NOT_A_BACKUP)
    return answer


def _asking(database: str, ask_id: str) -> dict[str, str]:
    if not is_a_name(database):
        raise ValueError("a backup names the landlord's name for one of the client's databases")
    if not is_a_name(ask_id):
        raise ValueError("an ask id is a lowercase DNS label")
    return {DATABASE: database, ASK_ID_KEY: ask_id}
