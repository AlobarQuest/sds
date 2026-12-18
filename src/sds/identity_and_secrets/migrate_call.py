"""The landlord's run of one member app's migrations as a call: what Release asks the secret store
module, and what it replies (D-172; rules 21, 23, 25, 30).

Release asks for the member's migrations to be run on one of its databases in a module call to
`landlord_replies.MODULE`, whose migrate caller makes the ask (`landlord_migrate`). A call's ask
and a reply's data are text, so each is a JSON object. The ask holds the run's `app`, `database`,
`command`, `commit`, and `ask_id`, and nothing else; its keys differ from every other ask's, so the
module tells them apart. The reply holds the same five and the run's `answer` by its value: for
done, the command's `exit_code`; for refused, the refusal's value as `refused`. The same answer
gives the same text.

`ask_id_of` is the one place a run's ask id is made: from the work's name outside the record
(`work_name`), the merged commit, and the database's name, so every ask for that run, the Warden's
retries among them, holds the same one, and the landlord runs it at most once (rule 21). A later
round merges another commit, so its run is a new one.

A reply never holds a couldn't check's reason, which can come from what the landlord said, or the
command's output. `read_reply` is strict (rule 30) and never raises on the reply: text of any other
shape, an unknown answer or refusal, a run other than the one asked, and an exit code outside 0 to
255 give couldn't check, in fixed words that never repeat the reply (rule 23). A couldn't check
reply gives `COULDNT_MIGRATE`, so the caller has one path for every couldn't check.
"""

import hashlib
from typing import Final

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.identity_and_secrets.landlord_migrate import (
    APP_KEY,
    ASK_ID_KEY,
    COMMAND_KEY,
    COMMIT_KEY,
    EXIT_CODE_KEY,
    Migrate,
    MigrateAnswer,
    MigrationRun,
    couldnt_migrate,
    is_an_exit_code,
)
from sds.identity_and_secrets.landlord_replies import ANSWER, REFUSED_KEY, is_a_name, refusal_named
from sds.identity_and_secrets.named import named
from sds.orchestrator.work_name import WorkName

DATABASE: Final = "database"
ASK_KEYS: Final = frozenset({APP_KEY, DATABASE, COMMAND_KEY, COMMIT_KEY, ASK_ID_KEY})
REPLY_KEYS: Final = ASK_KEYS | {ANSWER}
DONE_KEYS: Final = REPLY_KEYS | {EXIT_CODE_KEY}
WITH_REFUSAL: Final = REPLY_KEYS | {REFUSED_KEY}

# An ask id is a lowercase DNS label: this prefix and 32 hex characters of a digest.
ASK_ID_PREFIX: Final = "migrate-"

COULDNT_MIGRATE: Final = "the secret store module couldn't check the migrations' run"
NOT_AN_OBJECT: Final = "the run's reply isn't one JSON object with each key named once"
NOT_AN_ANSWER: Final = "the run's reply doesn't hold a run's answer"
NOT_ITS_KEYS: Final = "the run's reply's keys aren't the run's for its answer"
NOT_ASKED: Final = "the run's reply is about a run that wasn't asked"
NOT_A_REFUSAL: Final = "the run's reply's refusal isn't one the landlord gives"
NOT_AN_EXIT_CODE: Final = "the run's reply gives no exit code from 0 to 255"
REASONS: Final = frozenset(
    {
        COULDNT_MIGRATE,
        NOT_AN_OBJECT,
        NOT_AN_ANSWER,
        NOT_ITS_KEYS,
        NOT_ASKED,
        NOT_A_REFUSAL,
        NOT_AN_EXIT_CODE,
    }
)


def ask_id_of(work: WorkName, commit: str, database: str) -> str:
    """The ask id of the work's run of its migrations at `commit` on `database`: the same for each
    ask the work makes of it. `work` is the work's name outside, so a recreated work's ask id is
    never the old one's."""
    digest = hashlib.sha256(f"{work}\n{commit}\n{database}".encode()).hexdigest()
    return ASK_ID_PREFIX + digest[:32]


def ask(run: MigrationRun) -> str:
    """The ask to run `run`, once for its ask id. A name that isn't a landlord name is refused with
    `ValueError`."""
    return compact_text(_asking(run))


def asked(text: str) -> MigrationRun:
    """The run an ask names, for the module that's asked. Anything but the shape `ask` writes is
    refused with `ValueError`, which doesn't repeat the ask."""
    body = object_from(text) if type(text) is str else None
    if body is None or set(body) != ASK_KEYS:
        raise ValueError("the ask isn't one JSON object holding a run's five keys")
    given = {key: value for key, value in body.items() if type(value) is str}
    if len(given) != len(body):
        raise ValueError("the ask's values aren't text")
    run = MigrationRun(
        app=given[APP_KEY],
        database=given[DATABASE],
        command=given[COMMAND_KEY],
        commit=given[COMMIT_KEY],
        ask_id=given[ASK_ID_KEY],
    )
    _asking(run)
    return run


def reply(run: MigrationRun, answer: MigrateAnswer) -> str:
    """The reply's text for `run`. Anything but a run's answer is refused with `ValueError`."""
    if type(answer) is not MigrateAnswer:
        raise ValueError("a run's reply holds a run's answer")
    written: dict[str, object] = dict(_asking(run))
    written[ANSWER] = answer.answer.value
    if answer.exit_code is not None:
        written[EXIT_CODE_KEY] = answer.exit_code
    if answer.refusal is not None:
        written[REFUSED_KEY] = answer.refusal.value
    return compact_text(written)


def read_reply(text: object, run: MigrationRun) -> MigrateAnswer:
    """The run's answer in a reply's text, which is expected to be about `run`. A name that isn't
    one is the caller's mistake, refused with `ValueError`."""
    asking = _asking(run)
    body = object_from(text) if type(text) is str else None
    if body is None:
        return couldnt_migrate(NOT_AN_OBJECT)
    migrate = named(Migrate, body.get(ANSWER))
    if migrate is None:
        return couldnt_migrate(NOT_AN_ANSWER)
    if set(body) != _keys_of(migrate):
        return couldnt_migrate(NOT_ITS_KEYS)
    if {key: body[key] for key in asking} != asking:
        return couldnt_migrate(NOT_ASKED)
    if migrate is Migrate.DONE:
        code = body[EXIT_CODE_KEY]
        if not is_an_exit_code(code):
            return couldnt_migrate(NOT_AN_EXIT_CODE)
        return MigrateAnswer(Migrate.DONE, exit_code=code)
    if migrate is Migrate.REFUSED:
        refusal = refusal_named(body[REFUSED_KEY])
        if refusal is None:
            return couldnt_migrate(NOT_A_REFUSAL)
        return MigrateAnswer(Migrate.REFUSED, refusal=refusal)
    return couldnt_migrate(COULDNT_MIGRATE)


def _keys_of(migrate: Migrate) -> frozenset[str]:
    if migrate is Migrate.DONE:
        return DONE_KEYS
    return WITH_REFUSAL if migrate is Migrate.REFUSED else REPLY_KEYS


def _asking(run: MigrationRun) -> dict[str, str]:
    if type(run) is not MigrationRun:
        raise ValueError("a run asked is a `MigrationRun`")
    if not (is_a_name(run.app) and is_a_name(run.database)):
        raise ValueError("a run names the landlord's names for the client's app and database")
    return {
        APP_KEY: run.app,
        DATABASE: run.database,
        COMMAND_KEY: run.command,
        COMMIT_KEY: run.commit,
        ASK_ID_KEY: run.ask_id,
    }
