"""Release's run of the member's migrations, after the merge and the sets, before the deploy: one
run, on the one database the candidate's statement names (D-172, D-173). The stage refuses a member
with two databases for its app before this (`sds.release.stage`).

The run is one call to the secret store module, whose migrate caller makes the landlord's ask (rule
18), and it's asked until its reply is in this round. The ask names the footprint's app, the
database, the migration command the member's footprint picks (D-166), the commit the write put live,
and the run's ask id (`migrate_call.ask_id_of`), and nothing else (rule 25): the landlord builds
that commit's image itself and runs the command from it with the app's own settings, so no setting,
credential, or file is sent. Done with exit code 0 goes on to the deploy. Done with any other exit
code, or refused, gives the work out as stuck, naming the run's reply, and asks nothing after it, so
nothing is deployed (as D-143). The reply holds the refusal by name, such as `build_failed` or
`wrong_database`, which is where the Warden reads why.

The reply is read only when the module itself gave it (rule 16), and strictly: one about another run
is couldn't check, raised by name (rule 30). Done acted on the work's member alone, whatever its
exit code, since a run that failed may still have changed the database; the other answers acted on
nothing. Nothing may be deleted. The module's own couldn't check is asked again with the same ask,
up to `this_round.TRIES` tries (rule 21): the same ask id never runs twice, so asking again is safe.
After the last try, it raises `CouldntCheckError`, so the work waits at Release and is an alert past
its time limit (as D-145). The run's name takes the Warden's retries' suffix, with the same ask id,
so a retry gets the first run's answer and never runs it again. Nothing given back holds the
landlord's words or the run's output (rule 23).
"""

from dataclasses import dataclass
from typing import Final

from sds.identity_and_secrets import migrate_call
from sds.identity_and_secrets.landlord_migrate import Migrate, MigrateAnswer, MigrationRun
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.members_and_directives.footprint import Deploys
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.this_round import TRIES, after_retries
from sds.release.asking import Ask, ReadReply, asked
from sds.release.calls import CouldntCheckError

RUN_WHAT: Final = "the migrations' run"
REFUSED_LINE: Final = (
    "the landlord refused the run of the member's migrations, so the work is stuck at Release and "
    "nothing was deployed"
)
FAILED_LINE: Final = (
    "the member's migrations exited with a code other than 0, so the work is stuck at Release and "
    "nothing was deployed"
)
RUN_TRIES_USED: Final = (
    f"the secret store module couldn't check the migrations' run in any of its {TRIES} tries"
)


@dataclass(frozen=True)
class ToMigrate:
    """The migration command the member's footprint picks, and the database the candidate's
    statement names."""

    command: str
    database: str


def run_name(database: str) -> str:
    """The name of the call that runs the member's migrations on `database`: what it asks."""
    return f"the run of the member's migrations on the database {database}"


def the_run(
    given: Given, part: Deploys, member: str, commit: str, to_migrate: ToMigrate
) -> Returned | None:
    """The call or stuck outcome to give back, or None once the run is done with exit code 0.
    `commit` is the one the write put live."""
    run = MigrationRun(
        app=part.app,
        database=to_migrate.database,
        command=to_migrate.command,
        commit=commit,
        ask_id=migrate_call.ask_id_of(given.work_name(), commit, to_migrate.database),
    )
    done = asked(given, _ask(given, run, member), lambda data: _read(given, data, run, member))
    if isinstance(done, Returned):
        return done
    replied, answer = done
    if answer.answer is Migrate.REFUSED:
        return Returned(Outcome.STUCK, REFUSED_LINE, stuck_on=replied.call_name)
    if answer.exit_code != 0:
        return Returned(Outcome.STUCK, FAILED_LINE, stuck_on=replied.call_name)
    return None


def _ask(given: Given, run: MigrationRun, member: str) -> Ask:
    return Ask(
        name=after_retries(given, run_name(run.database)),
        what=RUN_WHAT,
        module=SECRET_STORE,
        ask=migrate_call.ask(run),
        may_act_on=(member,),
        line=f"the secret store module is asked to run the member's migrations on {run.database}",
        tries_used=RUN_TRIES_USED,
    )


def _read(given: Given, data: object, run: MigrationRun, member: str) -> ReadReply[MigrateAnswer]:
    answer = migrate_call.read_reply(data, run)
    couldnt_check = answer.answer is Migrate.COULDNT_CHECK
    if couldnt_check and answer.reason != migrate_call.COULDNT_MIGRATE:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, of=RUN_WHAT)
    done = answer.answer is Migrate.DONE
    return ReadReply(answer, couldnt_check, (member,) if done else ())
