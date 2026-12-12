"""What Release refuses by name before the merge, with no call (D-160): work that changes only a
setting, a statement that names a database, a setting whose name the landlord can't set, and a
setting for a member whose app doesn't deploy, so there's no app to set it on."""

import pytest

from sds.make.candidate import Candidate
from sds.orchestrator.entries import Called
from sds.propose.what_it_may_touch import ItemKind
from sds.release.stage import (
    A_DATABASE,
    NO_APP,
    NO_COMMIT,
    NOT_A_NAME,
    PUT,
    NotReleasableError,
)
from tests.orchestrator.release_part.conftest import Reader
from tests.release.after_the_merge.conftest import doesnt_deploy, gives, run_with
from tests.release.after_the_merge.deploys.conftest import THE_PART
from tests.release.after_the_merge.sets.conftest import (
    STATEMENT,
    Approved,
    Setting,
    approved_version,
    merged,
)
from tests.release.conftest import THE_MEMBER, WORK, candidate

CASES = {
    "only a setting": (Candidate(statement=STATEMENT), THE_PART, NO_COMMIT),
    "a database": (
        candidate(statement=(*STATEMENT, (ItemKind.DATABASE, "app-db"))),
        THE_PART,
        A_DATABASE,
    ),
    "a name the landlord can't set": (
        candidate(statement=((ItemKind.SETTING, "page size"),)),
        THE_PART,
        NOT_A_NAME,
    ),
    "an app that doesn't deploy": (candidate(statement=STATEMENT), doesnt_deploy(), NO_APP),
}


def refused(at, part, case):
    with pytest.raises(NotReleasableError) as raised:
        run_with(at, part)
    assert str(raised.value) == f"{WORK}: Release can't put this round's candidate live: {case}"


@pytest.mark.parametrize("what", CASES.keys())
def test_each_is_refused_by_name_before_the_write(what):
    made, part, case = CASES[what]
    refused(Approved(made=made, version=approved_version()), part, case)


def test_work_that_changes_only_a_setting_is_refused_until_the_warden_decides_it():
    assert NO_COMMIT == (
        "the candidate has no commit, and work that changes only a setting isn't released until "
        "the Warden decides it"
    )


def test_an_app_that_doesnt_deploy_by_the_time_of_the_merge_is_refused_too():
    refused(merged(), doesnt_deploy(), NO_APP)


@pytest.mark.parametrize("what", ["only a setting", "an app that doesn't deploy"])
def test_on_the_conveyor_nothing_is_asked_of_github(what):
    made, part, _ = CASES[what]
    setting = Setting()
    setting.reader = Reader(gives(THE_MEMBER, part))
    setting.flow.release_parts = setting.reader
    setting.to_release(made)
    setting.raised(NotReleasableError)
    assert [called for called in setting.flow.of(Called) if called.call.name == PUT] == []
    assert setting.flow.module.placed == []
