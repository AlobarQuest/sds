"""Change Manager's container is replaced and its placed credential is gone: the instance finds it
by Change Manager's own check, places the value the store holds through the landlord, and Change
Manager works again, with no person. Couldn't check places nothing."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Outbound
from sds.instance.change_manager_check import credential_taken
from sds.instance.outside_settings import CHANGE_MANAGER_HOST
from sds.instance.runner_alerts import RunnerAlert
from tests.instance.run.alerts.conftest import titled
from tests.instance.run.conftest import MADE_UP_CREDENTIAL

TITLE = RunnerAlert.CREDENTIAL_NOT_KNOWN_TO_WORK.title


@pytest.fixture
def works(settings, change_manager):
    """Change Manager's own answer now to whether the instance takes what it holds."""
    outbound = Outbound(change_manager, sleep=lambda seconds: None)
    host = settings.value_of(CHANGE_MANAGER_HOST)
    return lambda: credential_taken(host, outbound, timeout=5.0)


def test_a_replaced_change_manager_works_again_with_no_person(
    joined, run, container, landlord, works, hub
):
    once = run(joined())
    once()
    assert works() is Answer.PASSED
    first = container.files

    container.replaced()
    assert container.files != first
    assert works() is Answer.FAILED

    once()
    assert works() is Answer.PASSED
    assert container.file.read_text() == MADE_UP_CREDENTIAL
    assert landlord.places == [MADE_UP_CREDENTIAL] * 2
    assert titled(hub, TITLE) == []


def test_a_wrong_value_is_replaced(joined, run, container, works, wrong):
    container.place(container.file.name, wrong)

    run(joined())()

    assert works() is Answer.PASSED
    assert container.file.read_text() == MADE_UP_CREDENTIAL


def test_a_credential_that_works_is_left_alone(joined, run, container, landlord):
    container.place(container.file.name, MADE_UP_CREDENTIAL)

    run(joined())()

    assert landlord.places == []


@pytest.mark.parametrize("why", ["no answer", "a file that can't be read"])
def test_couldnt_check_places_nothing(joined, run, container, landlord, change_manager, wrong, why):
    if why == "no answer":
        change_manager.down = True
    else:
        container.place(container.file.name, wrong, mode=0o444)

    run(joined())()

    assert landlord.places == []


def test_the_lane_checks_no_more_often_than_its_setting(joined, passes, clock, change_manager):
    runner = passes(joined())
    runner.run(5)
    assert change_manager.checks == 2  # The check that failed, and the one after the place.
    clock.later(299)
    runner.run()
    assert change_manager.checks == 2
    clock.later(1)
    runner.run()
    assert change_manager.checks == 3
