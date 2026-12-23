"""House rule 3: a release that fails its checks once it's live is rolled back, and held (D-154).

On the conveyor, with Watch and report's own stage joined: a release whose app passed its health
read before the merge and fails it after the set time goes back to the commit before the
merge, the work is held once the app reports it, and the default branch then follows with a revert,
asking nothing more until a person lifts the hold. A release that passes its
health read is neither rolled back nor held. A release that changed a setting, which a revert
doesn't undo, is held with nothing rolled back."""

from dataclasses import replace

from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.members_and_directives.readiness import ReadyFor
from sds.modules.github import revert_call
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Held, Moved
from sds.orchestrator.stages import Stage
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.orchestrator.watch_and_report.nothing_rolled_back.conftest import held_as_is
from tests.watch_and_report.conftest import BASE, DEPLOYS, FAILED, PASSED


def _released(after):
    """Work whose app passed its health read before the merge, then answers `after` once live."""
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads = [COMMIT, COMMIT, BASE]
    watching.healths = [PASSED, after]
    return watching


def _placed(watching):
    stations = (watching.github, watching.running, watching.healthy, watching.landlord)
    return [len(station.placed) for station in stations]


def test_house_rule_3_a_live_release_that_fails_its_health_check_is_rolled_back_and_held():
    watching = _released(FAILED)
    flow = watching.flow

    assert watching.rolls_back().kind is StepKind.CHANGE_HELD

    [rollback] = watching.reverts_asked()
    asked = revert_call.asked(rollback.call.ask)
    assert (asked.work, asked.merged, asked.before) == (flow.work, COMMIT, BASE)
    [deploy] = watching.asked_of(SECRET_STORE)
    assert deploy.call.ask == deploy_call.ask(DEPLOYS.app, BASE)
    [hold] = flow.of(Held)
    assert (hold.stage, hold.commit) == (Stage.WATCH_AND_REPORT, BASE)
    placed, kept = _placed(watching), list(flow.record.kept)
    assert all(flow.step().kind is StepKind.CHANGE_HELD for _ in range(5))
    assert (_placed(watching), flow.record.kept) == (placed, kept)
    assert flow.of(Moved)[-1].stage is Stage.WATCH_AND_REPORT
    assert watching.lines() == []


def test_house_rule_3_a_live_release_that_passes_its_health_check_is_neither_rolled_back_nor_held():
    watching = _released(PASSED)

    assert watching.run().kind is StepKind.FINISHED

    assert watching.reverts_asked() == []
    assert watching.asked_of(SECRET_STORE) == []
    assert watching.flow.of(Held) == []


def test_house_rule_3_a_failed_release_that_changed_a_setting_is_held_with_nothing_rolled_back():
    watching = held_as_is()

    [hold] = watching.flow.of(Held)
    assert (hold.stage, hold.commit) == (Stage.WATCH_AND_REPORT, None)
    assert watching.reverts_asked() == []
    assert watching.asked_of(SECRET_STORE) == []
    assert watching.lines() == []


def test_house_rule_3_a_release_is_rolled_back_though_deploy_was_turned_off_since():
    watching = _released(FAILED)
    member, part = watching.reader.gives(None)
    off = replace(part, off=(ReadyFor.DEPLOY, ReadyFor.MIGRATIONS))
    watching.reader.gives = lambda asked: (member, off)

    assert watching.rolls_back().kind is StepKind.CHANGE_HELD

    [deploy] = watching.asked_of(SECRET_STORE)
    assert deploy.call.ask == deploy_call.ask(DEPLOYS.app, BASE)
    [hold] = watching.flow.of(Held)
    assert (hold.stage, hold.commit) == (Stage.WATCH_AND_REPORT, BASE)
