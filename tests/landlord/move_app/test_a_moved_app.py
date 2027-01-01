"""An app that already runs, from the landlord's list and proof of it to its member onboarded:
`sds-onboard` and the landlord's own commands, over the tests' fakes, each given just the file that
the other printed."""

import json

import pytest

from sds.checks.result import Answer
from sds.instance.onboard_member import (
    AWAITING_THE_CLIENT,
    AWAITING_THE_MOVE,
    ON_THE_RECORD,
    REFUSED,
    main,
)
from sds.landlord.approval_file import approval_from
from sds.landlord.move_app import CHECKS, MOVE, answered, move
from sds.members_and_directives.onboard import Onboarding
from sds.members_and_directives.readiness import ReadyFor
from sds.members_and_directives.readiness_checks import Readers
from sds.record.member_parts import Onboarded
from sds.record.onboarding_in_force import in_force
from tests.instance.onboard.conftest import (
    landlord,
    record,
    settings_file,
    structlog_as_it_was,
    values,
)
from tests.landlord.move_app.conftest import moving_landlord
from tests.landlord.take_over.conftest import APP, DATABASE, taking
from tests.members_and_directives.onboarding import conftest as onboardings
from tests.members_and_directives.onboarding.conftest import MEMBER, PERSON, answer
from tests.members_and_directives.onboarding.take_over.conftest import (
    APP_ID,
    DATABASE_ID,
    TAKES_OVER,
)
from tests.members_and_directives.readiness.conftest import (
    FakeApp,
    FakeDeploys,
    FakePush,
    FakeRepository,
)

__all__ = ["landlord", "record", "settings_file", "structlog_as_it_was", "taking", "values"]

MIGRATIONS = f"""\
[migrations]
command = "migrate"
path = "db/migrations"
databases = ["{onboardings.DATABASE}"]

[creates]"""
FILE = (
    TAKES_OVER.replace(APP_ID, APP)
    .replace(DATABASE_ID, DATABASE)
    .replace('"example-owner"', '"made-up-owner"')
    .replace('"example-app"', '"shop"')
    .replace("[creates]", MIGRATIONS)
)


@pytest.fixture
def server(tmp_path, taking, monkeypatch):
    """The landlord's server, which keeps the app's list with the proof the landlord made of its
    database's backup."""
    taking.run()
    proven = {key: taking.kept()[key] for key in ("time", "reason", "proofs")}
    with moving_landlord(tmp_path / "server", monkeypatch) as moving:
        moving.keep_the_list(**proven)
        yield moving


@pytest.fixture
def onboards(tmp_path, settings_file, record, landlord, server, capsys):
    """Runs `sds-onboard` at the server's time with the member's file, the landlord's kept list, and
    `moved`, the text of the file of the move; gives its exit code and the lines it printed."""
    app = FakeApp()
    readers = Readers(
        FakeRepository(),
        app.read_running_commit,
        app.read_health,
        app.read_https,
        FakePush().ran,
        FakeDeploys().before,
    )
    parts = Onboarding(record, landlord, lambda footprint: readers)
    footprint = tmp_path / "footprint.toml"
    footprint.write_text(FILE)
    kept = server.state / "take-overs" / f"client-a.{APP}.json"

    def run_it(moved=None):
        argv = ["--settings", str(settings_file), "--footprint", str(footprint), "--by", PERSON]
        argv += ["--take-over", str(kept)]
        if moved is not None:
            path = tmp_path / "moved.json"
            path.write_text(moved)
            argv += ["--moved", str(path)]
        capsys.readouterr()
        code = main(argv, parts_of=lambda *given: parts, now=server.running.launches.now)
        return code, capsys.readouterr().out.splitlines()

    return run_it


def moves(server, approval):
    """The landlord's move, given the text of the approval."""
    read = approval_from(approval.encode())
    return answered(server.steps, CHECKS[MOVE], lambda steps: move(steps, read), only_reads=False)


def shown(server, capsys):
    """What the landlord prints of the move."""
    capsys.readouterr()
    assert server.show().answer is Answer.PASSED
    [line] = capsys.readouterr().out.splitlines()
    return line


def test_an_app_that_runs_is_listed_approved_moved_and_onboarded(
    server, onboards, record, landlord, capsys
):
    assert onboards()[0] == AWAITING_THE_CLIENT
    answer(record)
    code, [approval, said] = onboards()
    assert code == AWAITING_THE_MOVE
    assert "move_app move" in json.loads(said)["next"]

    assert moves(server, approval).answer is Answer.PASSED
    moved = shown(server, capsys)
    for _ in range(2):
        assert onboards(moved)[0] == ON_THE_RECORD
    assert [type(entry) for entry in record.kept].count(Onboarded) == 1
    force = in_force(record.entries(MEMBER))
    assert force is not None and force.onboarded.features == tuple(ReadyFor)
    # It was asked for before the client approved, and nothing else ever was.
    assert [kind for kind, _ in landlord.asked] == ["change manager"]


def test_an_app_put_back_before_its_onboarded_isnt_onboarded(server, onboards, record, capsys):
    onboards()
    answer(record)
    _, [approval, _] = onboards()
    assert moves(server, approval).answer is Answer.PASSED
    assert server.put_back().answer is Answer.PASSED
    code, [said] = onboards(shown(server, capsys))
    assert (code, "doesn't say the app is moved" in json.loads(said)["reason"]) == (REFUSED, True)
    assert Onboarded not in [type(entry) for entry in record.kept]


def test_a_file_of_the_move_that_cant_be_read_is_refused(onboards, record, tmp_path):
    onboards()
    answer(record)
    added = list(record.kept)
    code, [said] = onboards("not JSON")
    assert (code, "app's move is refused" in json.loads(said)["reason"]) == (REFUSED, True)
    assert record.kept == added
