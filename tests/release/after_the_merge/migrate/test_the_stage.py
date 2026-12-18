"""Release's stage with a statement of databases to migrate (D-172): after the merge and the head
read, the member's migrations run on each database in the statement's order, then the head is read
again, then the deploy. Done with exit code 0 goes on; a refused run, or one that exits with
another code, gives the work out as stuck, and nothing is deployed. The run comes after the sets."""

import pytest

from sds.identity_and_secrets import migrate_call
from sds.identity_and_secrets.landlord_migrate import Migrate, MigrateAnswer
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.members_and_directives.footprint import MakePart
from sds.modules.github import head_call
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Outcome
from sds.propose.what_it_may_touch import ItemKind
from sds.release.deploy import DEPLOY, HEAD
from sds.release.migrations import FAILED_LINE, REFUSED_LINE
from sds.release.stage import NO_APP, NO_MIGRATIONS, NoMakePartError, NotReleasableError
from tests.release.after_the_merge.conftest import doesnt_deploy
from tests.release.after_the_merge.deploys.conftest import head_reply
from tests.release.after_the_merge.migrate.conftest import (
    FIRST,
    HEAD_AGAIN,
    MIGRATIONS,
    REFUSED_RUN,
    RUN_FIRST,
    RUN_SECOND,
    SECOND,
    both_run,
    exited,
    first_run,
    headed,
    merged,
    migrating,
    run_reply,
    run_with,
    the_run,
)
from tests.release.after_the_merge.sets.conftest import FIRST as FIRST_SETTING
from tests.release.after_the_merge.sets.conftest import SECOND as SECOND_SETTING
from tests.release.after_the_merge.sets.conftest import (
    SET_FIRST,
    SET_SECOND,
    Approved,
    approved_version,
    set_reply,
)
from tests.release.after_the_merge.sets.conftest import STATEMENT as SETTINGS
from tests.release.conftest import ANSWERS, COMMIT, MEMBER, THE_MEMBER, candidate, put_reply


def test_after_the_head_read_the_first_databases_migrations_are_run():
    returned = run_with(headed())
    assert returned.outcome is Outcome.CALL
    assert returned.call == ModuleCall(
        name=RUN_FIRST,
        ask=migrate_call.ask(the_run(FIRST)),
        module=SECRET_STORE,
        may_act_on=(MEMBER,),
        may_delete=(),
    )


def test_the_run_names_the_footprints_command_the_apps_name_and_the_merged_commit():
    returned = run_with(headed())
    assert returned.call is not None
    run = migrate_call.asked(returned.call.ask)
    assert (run.app, run.command, run.commit) == ("app-a-web", MIGRATIONS.command, COMMIT)


def test_after_the_first_run_exits_0_the_second_database_is_run():
    returned = run_with(first_run())
    assert returned.call is not None
    assert returned.call.name == RUN_SECOND
    assert migrate_call.asked(returned.call.ask) == the_run(SECOND)


def test_after_the_last_run_the_head_is_read_again_then_the_deploy_is_asked():
    returned = run_with(both_run())
    assert returned.call == ModuleCall(
        name=HEAD_AGAIN, ask=head_call.ask(COMMIT), module=GITHUB, may_act_on=(), may_delete=()
    )
    returned = run_with(both_run().reply(head_reply(), name=HEAD_AGAIN))
    assert returned.call is not None and returned.call.name == DEPLOY


@pytest.mark.parametrize("code", [1, 2, 255])
def test_a_run_that_exits_non_zero_is_stuck_and_nothing_is_deployed(code):
    at = headed().reply(run_reply(FIRST, exited(code)), name=RUN_FIRST)
    returned = run_with(at)
    assert (returned.outcome, returned.line, returned.stuck_on) == (
        Outcome.STUCK,
        FAILED_LINE,
        RUN_FIRST,
    )
    assert returned.call is None


def test_a_refused_run_is_stuck_and_nothing_after_it_is_asked():
    at = first_run().reply(run_reply(SECOND, REFUSED_RUN), name=RUN_SECOND)
    returned = run_with(at)
    assert (returned.outcome, returned.line, returned.stuck_on) == (
        Outcome.STUCK,
        REFUSED_LINE,
        RUN_SECOND,
    )
    assert returned.call is None


def test_a_run_refused_for_a_commit_not_on_the_apps_branch_is_stuck_and_nothing_is_deployed():
    off_branch = MigrateAnswer(Migrate.REFUSED, refusal=Refusal.COMMIT_NOT_ON_BRANCH)
    returned = run_with(first_run().reply(run_reply(SECOND, off_branch), name=RUN_SECOND))
    assert (returned.outcome, returned.line, returned.stuck_on) == (
        Outcome.STUCK,
        REFUSED_LINE,
        RUN_SECOND,
    )
    assert returned.call is None


def test_the_runs_come_after_the_sets_and_the_head_is_read_again_after_both():
    statement = (*SETTINGS, (ItemKind.DATABASE, FIRST))
    at = Approved(made=candidate(statement=statement), version=approved_version())
    at.reply(put_reply(ANSWERS["done"])).reply(head_reply(), name=HEAD)
    for name, reply, after in [
        (SET_FIRST, set_reply(FIRST_SETTING), SET_SECOND),
        (SET_SECOND, set_reply(SECOND_SETTING), RUN_FIRST),
        (RUN_FIRST, run_reply(FIRST), HEAD_AGAIN),
    ]:
        returned = run_with(at)
        assert returned.call is not None and returned.call.name == name
        at.reply(reply, name=name)
        returned = run_with(at)
        assert returned.call is not None and returned.call.name == after


def test_a_database_for_a_member_whose_footprint_names_no_migrations_is_refused_before_the_write():
    with pytest.raises(NotReleasableError) as raised:
        run_with(migrating(), make_part=MakePart(THE_MEMBER, "a-web"))
    assert str(raised.value).endswith(NO_MIGRATIONS)


def test_a_database_with_no_make_part_given_raises_by_name():
    with pytest.raises(NoMakePartError):
        run_with(migrating(), make_part=None)


def test_a_database_for_an_app_that_doesnt_deploy_is_refused_after_the_merge_too():
    with pytest.raises(NotReleasableError) as raised:
        run_with(merged(), part=doesnt_deploy())
    assert str(raised.value).endswith(NO_APP)
