"""The landlord's contract for running one member app's migrations on one of the client's databases
(D-172), stated here once, and its caller, part of the secret store module's landlord caller
(D-130). What every ask shares, the name, the refusal, and how an ask is sent (`Asker`), is in
`landlord_replies`.

- The ask: one `POST` to `MIGRATE_PATH` on the landlord's host, with the body
  `{"app": "<name>", "resource": "<name>", "command": "<pick>", "commit": "<commit>",
  "ask_id": "<ask id>"}` and nothing else. `app` and `resource` are the landlord's names for one of
  the client's apps and one of its databases; the instance sends no host, database name, or
  credential. `command` names a migration command the npm toolchain module declares (`MIGRATIONS`),
  never the command itself; `commit` is the merged commit, 40 lowercase hex characters, whose image
  the command runs from; the ask id names this one run: a lowercase DNS label, which the caller
  makes once for each run it means and sends again each time it asks again. A command, commit, or
  ask id of another shape is the caller's mistake and raises `ValueError` as the run is made, so
  before anything is sent.
- `200`: done. Exactly `{"resource", "ask_id", "exit_code"}`: the name and the ask id asked, and
  the command's exit code, a whole number from 0 to 255. Done is the run's end, whatever its exit
  code: the caller reads a code other than 0 as a failed run. The reply never holds the command's
  output, which can hold a secret (rule 23). Asked again with the same ask id, the landlord gives
  the first reply and runs nothing again (rule 21). A run's container or image the landlord
  couldn't remove afterward doesn't change its answer: the landlord logs it by name.
- `403`: exactly one of `MIGRATE_REFUSALS`, and no migration ran: the landlord's one refusal,
  `not_on_the_list`, the app or the database isn't on the client's list; `commit_not_on_branch`,
  the commit isn't on the branch the hosting deploys the app from, by GitHub's compare;
  `wrong_database`, the app's own settings, which the run uses, name a database other than the one
  asked; or `build_failed`, the commit's image was built and the build failed. A refusal isn't kept
  for its ask id: asked again, the landlord checks and builds again.
- Anything else couldn't check, and the landlord's text never reaches a reason. The landlord gives
  no other answer when it can't tell which database the app's settings name, and for a build that
  couldn't be started or whose end it never saw. A run the landlord started and never saw end stays
  couldn't check for its ask id, so it's never run twice.

The landlord builds the merged commit's image from the member's own Dockerfile, then runs the
command from it (D-173), and answers only once the run has ended, which can take as long as its own
time limits on the build and the run. So the caller's `Asker` is given `MIGRATE_TIMEOUT`, longer
than the landlord's code allows both together, with room for fetching the commit. The landlord's
area can't be imported here, so its tests hold the timeout above its limits.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn, TypeGuard

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_deploy import is_a_commit
from sds.identity_and_secrets.landlord_launch import check_rest
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_STATUS,
    RESOURCE,
    Asker,
    Refusal,
    is_a_name,
    refusal_among,
)
from sds.modules.toolchain.npm_commands import MIGRATIONS

MIGRATE_PATH: Final = "/v1/migrate"
APP_KEY: Final = "app"
COMMAND_KEY: Final = "command"
COMMIT_KEY: Final = "commit"
ASK_ID_KEY: Final = "ask_id"
EXIT_CODE_KEY: Final = "exit_code"
ASK_KEYS: Final = frozenset({APP_KEY, RESOURCE, COMMAND_KEY, COMMIT_KEY, ASK_ID_KEY})
DONE_KEYS: Final = frozenset({RESOURCE, ASK_ID_KEY, EXIT_CODE_KEY})
DONE_STATUS: Final = 200
MIGRATE_REFUSALS: Final = frozenset(
    {
        Refusal.NOT_ON_THE_LIST,
        Refusal.COMMIT_NOT_ON_BRANCH,
        Refusal.WRONG_DATABASE,
        Refusal.BUILD_FAILED,
    }
)
EXIT_CODES: Final = range(256)
# Seconds: the landlord's most for one build and one run (1800 each), and half an hour, for the
# commit's copy with every request tried three times (1440), the probe of the build's network (120),
# and the rest.
MIGRATE_TIMEOUT: Final = 5400.0


class Migrate(Enum):
    DONE = "done"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare it with `is`")


@dataclass(frozen=True, kw_only=True)
class MigrationRun:
    """One run asked: the app whose migrations run, the database they run on, the declared
    command's name, the merged commit, and the ask id. A command, commit, or ask id of another
    shape is the caller's mistake, raised as it's made; a name of another shape is refused when
    it's asked, `not_a_name`, as every ask refuses one."""

    app: str
    database: str
    command: str
    commit: str
    ask_id: str

    def __post_init__(self) -> None:
        if not is_a_name(self.ask_id):
            raise ValueError("an ask id is a lowercase DNS label, such as a uuid")
        if not is_a_commit(self.commit):
            raise ValueError("a commit is 40 lowercase hex characters")
        if type(self.command) is not str or self.command not in MIGRATIONS:
            raise ValueError("a migration command is one the npm module declares, by its name")
        if not (isinstance(self.app, str) and isinstance(self.database, str)):
            raise ValueError("a run names its app and its database as text")


@dataclass(frozen=True)
class MigrateAnswer:
    """Done gives the exit code alone; refused gives the refusal; couldn't check gives a reason.
    Each gives nothing else."""

    answer: Migrate
    exit_code: int | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Migrate) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Migrate`, and its reason is text")
        if (self.answer is Migrate.DONE) is not is_an_exit_code(self.exit_code):
            raise ValueError("done gives an exit code from 0 to 255; the others give none")
        check_rest(self.answer is Migrate.REFUSED, self.answer is Migrate.COULDNT_CHECK, self)

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare its `answer` with `is`")


def is_an_exit_code(code: object) -> TypeGuard[int]:
    return type(code) is int and code in EXIT_CODES


def migrate_body(run: MigrationRun) -> dict[str, str]:
    """The ask's body, whose name and ask id the reply echoes."""
    return {
        APP_KEY: run.app,
        RESOURCE: run.database,
        COMMAND_KEY: run.command,
        COMMIT_KEY: run.commit,
        ASK_ID_KEY: run.ask_id,
    }


def migrate_answer_from(status: int, body: bytes, run: MigrationRun) -> MigrateAnswer:
    """The answer the landlord's reply gives to `run`."""
    if status == DONE_STATUS:
        given = object_from(body)
        if given is None or set(given) != DONE_KEYS:
            return couldnt_migrate("the landlord's run isn't of the contract")
        if (given[RESOURCE], given[ASK_ID_KEY]) != (run.database, run.ask_id):
            return couldnt_migrate("the landlord's run isn't the one asked")
        code = given[EXIT_CODE_KEY]
        if not is_an_exit_code(code):
            return couldnt_migrate("the landlord's run gives no exit code from 0 to 255")
        return MigrateAnswer(Migrate.DONE, exit_code=code)
    refusal = refusal_among(body, MIGRATE_REFUSALS) if status == REFUSED_STATUS else None
    if refusal is not None:
        return MigrateAnswer(Migrate.REFUSED, refusal=refusal)
    return couldnt_migrate(f"the landlord answered {status}, which its contract doesn't name")


def couldnt_migrate(reason: str) -> MigrateAnswer:
    return MigrateAnswer(Migrate.COULDNT_CHECK, reason=reason)


class MigrateCaller:
    """Asks the landlord to run one member app's migrations on one of the client's databases,
    through `asker`."""

    def __init__(self, asker: Asker) -> None:
        if not isinstance(asker, Asker):
            raise ValueError("a caller sends through an `Asker`")
        self._asker = asker

    def __repr__(self) -> str:
        return f"MigrateCaller({self._asker!r})"

    def migrate(self, run: MigrationRun) -> MigrateAnswer:
        """Asks the landlord for `run`, once for its ask id. Asking again with the same ask id is
        safe and runs nothing more."""
        if type(run) is not MigrationRun:
            raise ValueError("a run asked is a `MigrationRun`")
        if not (is_a_name(run.app) and is_a_name(run.database)):
            return MigrateAnswer(Migrate.REFUSED, refusal=Refusal.NOT_A_NAME)
        reply = self._asker.ask(MIGRATE_PATH, migrate_body(run))
        if isinstance(reply, str):
            return couldnt_migrate(reply)
        return migrate_answer_from(reply.status, reply.body, run)
