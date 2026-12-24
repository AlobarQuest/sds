"""Rule 21, for an exposure's rotation that waits for another: a repeat finds it, a restart loses
nothing, and its alerts say what it waits for."""

from sds.identity_and_secrets.rotation_call import Step
from sds.intake.answers import Taken
from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF
from sds.orchestrator.stages import Stage
from tests.instance.run.alerts.conftest import titled

EXPOSED = "A secret SDS rotates is exposed"


def test_rule_21_a_repeat_of_the_report_finds_the_rotation_that_waits(instance):
    scheduled = instance.scheduled()
    instance.step_until_asked(scheduled, Step.SWITCH)

    first, again = instance.report(), instance.report("another made-up Warden")

    assert first.taken is again.taken is Taken.STORED
    assert again.work == first.work
    assert instance.record.works() == (scheduled, first.work)


def test_rule_21_a_rotation_that_waits_starts_by_itself_after_a_restart(instance):
    scheduled = instance.scheduled()
    instance.step_until_asked(scheduled, Step.SWITCH)
    work = instance.report().work
    instance.passes.run()
    assert instance.asked(work) == []

    instance.start()
    instance.run_until(lambda: instance.is_finished(work))

    assert instance.order() == [scheduled, work]


def test_rule_21_the_alerts_of_a_rotation_that_waits_say_what_for(instance, hub):
    scheduled = instance.scheduled()
    instance.until_stuck(scheduled)
    work = instance.report().work

    instance.passes.run(2)
    [told] = titled(hub, EXPOSED)
    assert scheduled in told["message"] and instance.secret in told["message"]

    instance.clock.later(instance.settings.value_of(TIME_LIMIT_SETTING_OF[Stage.MAKE]) + 1)
    instance.passes.run(2)
    [late] = [each for each in hub.sent if each["title"].endswith(f"at Make: {work}")]
    assert f"until {scheduled}" in late["message"]


def test_rule_21_an_exposure_is_told_of_until_its_rotation_ends(instance, hub):
    work = instance.report().work
    instance.passes.run()
    assert len(titled(hub, EXPOSED)) == 1
    instance.run_until(lambda: instance.is_finished(work))
    instance.passes.run()

    instance.report("another made-up Warden")
    instance.passes.run(2)

    assert len(titled(hub, EXPOSED)) == 2
