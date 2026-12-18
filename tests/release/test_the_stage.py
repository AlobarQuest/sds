"""Release's stage up to the write: this round's candidate, refused by name when Release can't put
it live whole, and the one call that asks the GitHub module to put it on the default branch."""

import pytest

from sds.make.candidate import Candidate
from sds.modules.github import put_call
from sds.modules.github.files_changed_call import MODULE
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import ConflictError, Made, Outcome
from sds.orchestrator.kind_of_work import Door
from sds.orchestrator.this_round import MakesLineError
from sds.propose.what_it_may_touch import ItemKind
from sds.release.stage import (
    A_DATABASE,
    NO_COMMIT,
    NO_MEMBER,
    NOTHING_MADE,
    PUT,
    VERIFY_NOT_DONE,
    NotReleasableError,
    ReleaseStage,
)
from sds.verify.stage import MakesLineError as VerifysMakesLineError
from tests.orchestrator.conftest import InMemoryRecord
from tests.release.conftest import (
    BASE,
    BY_THE_CHECK,
    COMMIT,
    MEMBER,
    WORK,
    AtRelease,
    candidate,
    given_on,
)

STATEMENT = ((ItemKind.SETTING, "PAGE_SIZE"),)
A_DATABASE_STATEMENT = ((ItemKind.SETTING, "PAGE_SIZE"), (ItemKind.DATABASE, "app-db"))


def refused(at_release, case):
    raised = at_release.raised(NotReleasableError)
    assert str(raised) == f"{WORK}: Release can't put this round's candidate live: {case}"


def test_release_asks_the_github_module_to_put_the_candidate_on_the_default_branch(at_release):
    returned = at_release.run()
    assert returned.outcome is Outcome.CALL
    assert returned.call == ModuleCall(
        name=PUT,
        ask=put_call.ask(COMMIT, BASE),
        module=MODULE,
        may_act_on=(MEMBER,),
        may_delete=(),
    )


def test_work_something_happened_to_start_is_asked_for_the_same_way():
    returned = AtRelease(door=Door.SOMETHING_HAPPENED).run()
    assert returned.call is not None
    assert put_call.asked(returned.call.ask) == (COMMIT, BASE)


def test_release_reached_with_nothing_made_is_refused_by_name():
    refused(AtRelease(made=None, verified=Outcome.NOTHING_NEEDED), NOTHING_MADE)


def test_a_candidate_with_no_commit_is_refused_by_name():
    refused(AtRelease(made=Candidate(statement=STATEMENT)), NO_COMMIT)


def test_a_candidate_whose_statement_names_a_database_is_refused_by_name():
    refused(AtRelease(made=candidate(statement=A_DATABASE_STATEMENT)), A_DATABASE)


def test_a_candidate_whose_statement_names_only_migrations_is_still_refused_by_name():
    """Make states a database to migrate (D-172), but the landlord's run and Release's call wait on
    where the merged commit's image comes from (D-173): until then, nothing is merged."""
    migrates = ((ItemKind.DATABASE, "app-db"), (ItemKind.DATABASE, "app-db-2"))
    refused(AtRelease(made=candidate(statement=migrates)), A_DATABASE)


@pytest.mark.parametrize("door", list(Door))
def test_a_work_with_no_member_is_refused_by_name(door):
    refused(AtRelease(door=door, first=None), NO_MEMBER)


@pytest.mark.parametrize("verified", [Outcome.FAILED, Outcome.NOTHING_NEEDED, None])
def test_verifys_line_in_this_round_must_be_done(verified):
    refused(
        AtRelease(door=Door.SOMETHING_HAPPENED, accepted=BY_THE_CHECK, verified=verified),
        VERIFY_NOT_DONE,
    )


def test_makes_done_line_with_no_candidate_raises_by_name(at_release):
    entries = tuple(entry for entry in at_release.entries() if not isinstance(entry, Made))
    with pytest.raises(MakesLineError):
        ReleaseStage().run(given_on(entries))


def test_verify_raises_the_same_error_for_makes_line():
    assert VerifysMakesLineError is MakesLineError


def test_the_record_refuses_a_second_candidate_in_one_round(at_release):
    record = InMemoryRecord()
    [made] = [entry for entry in at_release.entries() if isinstance(entry, Made)]
    record.add(made)
    other = Made(
        work=made.work,
        stage=made.stage,
        round=made.round,
        by=made.by,
        at=made.at,
        candidate=candidate(commit="9" * 40),
    )
    with pytest.raises(ConflictError):
        record.add(other)
