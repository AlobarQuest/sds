"""Work at Release whose candidate's statement names databases to migrate, for a member's app that
deploys: the head read, each run of the member's migrations, the head read again, and the deploy,
each replied to by hand on `AtRelease` with the member's footprint Make part given, or by a station
of its own on the conveyor (`Migrating`).

Each name is written out here, so a test doesn't read a run's name, or the second head read's, from
the code it checks.
"""

from dataclasses import replace

from sds.identity_and_secrets import migrate_call
from sds.identity_and_secrets.landlord_migrate import (
    Migrate,
    MigrateAnswer,
    MigrationRun,
    couldnt_migrate,
)
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.members_and_directives.footprint import MakePart, Migrations, ReleasePart
from sds.orchestrator.calls import Reply
from sds.propose.what_it_may_touch import ItemKind
from sds.release.deploy import HEAD
from sds.release.stage import ReleaseStage
from tests.release.after_the_merge.deploys.conftest import (
    APP,
    THE_PART,
    Deploying,
    head_reply,
)
from tests.release.conftest import (
    ANSWERS,
    COMMIT,
    MEMBER,
    MODULE_ACTOR,
    THE_MEMBER,
    WORK_NAME,
    AtRelease,
    candidate,
    put_reply,
)

FIRST, SECOND = "app-db", "app-db-audit"
STATEMENT = ((ItemKind.DATABASE, FIRST), (ItemKind.DATABASE, SECOND))
MIGRATIONS = Migrations(command="migrate", path="migrations", databases=(FIRST, SECOND))
MAKE_PART = MakePart(THE_MEMBER, "a-web", migrations=MIGRATIONS)
HEAD_AGAIN = f"{HEAD}, read again before the deploy"


def run_name(database):
    return f"the run of the member's migrations on the database {database}"


RUN_FIRST, RUN_SECOND = run_name(FIRST), run_name(SECOND)


def the_run(database=FIRST, commit=COMMIT, work=WORK_NAME):
    """The run Release asks for `database`, at `commit`, with the ask id written out."""
    return MigrationRun(
        app=APP,
        database=database,
        command="migrate",
        commit=commit,
        ask_id=migrate_call.ask_id_of(work, commit, database),
    )


def exited(code=0):
    return MigrateAnswer(Migrate.DONE, exit_code=code)


REFUSED_RUN = MigrateAnswer(Migrate.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
COULDNT_RUN = couldnt_migrate("made-up")


def run_reply(database=FIRST, answer=None, commit=COMMIT, acted_on=None, by=MODULE_ACTOR):
    """The run's reply about `database`, exit code 0 unless `answer` says otherwise, which acted on
    the member for done unless `acted_on` says otherwise."""
    answer = exited() if answer is None else answer
    if acted_on is None:
        acted_on = (MEMBER,) if answer.answer is Migrate.DONE else ()
    data = migrate_call.reply(the_run(database, commit), answer)
    return Reply(by=by, data=data, acted_on=acted_on)


def run_with(at, part: ReleasePart = THE_PART, make_part: MakePart | None = MAKE_PART):
    """Release's stage, run on `at`'s given with the Release and Make parts passed in."""
    given = replace(at.given(), release_part=part, make_part=make_part)
    return ReleaseStage().run(given)


def migrating(statement=STATEMENT):
    return AtRelease(made=candidate(statement=statement))


def merged(statement=STATEMENT):
    """Work at Release with databases to migrate, whose write's one try replied done."""
    return migrating(statement).reply(put_reply(ANSWERS["done"]))


def headed(statement=STATEMENT):
    """`merged`, with the head read replying the candidate's commit."""
    return merged(statement).reply(head_reply(), name=HEAD)


def first_run(statement=STATEMENT):
    """`headed`, with the first database's run done, exit code 0."""
    return headed(statement).reply(run_reply(FIRST), name=RUN_FIRST)


def both_run():
    """`first_run`, with the second database's run done, exit code 0."""
    return first_run().reply(run_reply(SECOND), name=RUN_SECOND)


class Migrating(Deploying):
    """`Deploying`, with a footprint Make part reader joined and a candidate whose statement names
    databases. The secret store module's station answers each run done with exit code 0, unless
    `answers` holds another answer, or None, for its name, and each deploy as `Deploying` does."""

    def __init__(self, make_part=MAKE_PART):
        super().__init__()
        self.make_reader = MakeReader(make_part)
        self.flow.make_parts = self.make_reader
        self.landlord.answer = self.secret_store

    def secret_store(self, placed):
        name = placed.call.name
        if not name.startswith("the run of "):
            return self.deploy(placed)
        run = migrate_call.asked(placed.call.ask)
        answer = self.answers.get(name, exited())
        return None if answer is None else run_reply(run.database, answer, run.commit)

    def to_release(self, made=None):
        return super().to_release(made or candidate(statement=STATEMENT))

    def runs_placed(self):
        """Each run the secret store module was asked."""
        return [
            migrate_call.asked(placed.call.ask)
            for placed in self.landlord.placed
            if placed.call.name.startswith("the run of ")
        ]


class MakeReader:
    """Gives `make_part` for each member it's asked about, and keeps each ask."""

    def __init__(self, make_part):
        self.make_part_given = make_part
        self.asked = []

    def make_part(self, member):
        self.asked.append(member)
        return THE_MEMBER, self.make_part_given
