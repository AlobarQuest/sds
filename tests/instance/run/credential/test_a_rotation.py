"""What a credential that isn't there does to a rotation, whose switch asks the same check: a
container replaced right after the new value was placed fails the switch, and the old value is put
back in the new container, so Change Manager works. Once a rotation is done, a put-back places its
new value."""

from sds.identity_and_secrets.placing_turn import SETTLES
from sds.identity_and_secrets.rotation_call import Why
from sds.instance.credential_lane import CredentialLane
from sds.instance.credential_settings import CREDENTIAL_CHECK_EVERY
from sds.instance.instance_secrets import client_of
from sds.instance.runner import Runner
from sds.intake.rotation_lane import RotationLane
from sds.orchestrator.conveyor import StepKind
from tests.instance.run.conftest import MADE_UP_CREDENTIAL
from tests.instance.run.test_rotation_wired import DueAges, held, switches
from tests.instance.run.test_rotation_wired import run as rotate


def test_a_container_replaced_during_the_switch_gets_the_old_value_back(
    joined, settings, outside, clock, landlord, container, credential, bitwarden, record
):
    container.place(container.file.name, MADE_UP_CREDENTIAL)
    wired = joined(RotationLane, ages=DueAges(client_of(settings), clock()))

    def replaced_after_a_new_value():
        if landlord.places[-1] != MADE_UP_CREDENTIAL:
            container.replaced()

    landlord.after = replaced_after_a_new_value

    work, finished = rotate(wired, clock, settings)

    assert not finished
    switched = switches(record, work)
    assert switched
    assert all(Why.NEW_REFUSED.value in data for data in switched)
    assert container.file.read_text() == MADE_UP_CREDENTIAL
    assert held(settings, bitwarden).reveal() == MADE_UP_CREDENTIAL
    assert credential.opens(held(settings, bitwarden))


def test_after_a_rotation_a_replaced_container_gets_the_new_value(
    joined, settings, clock, landlord, container, bitwarden
):
    container.place(container.file.name, MADE_UP_CREDENTIAL)
    lanes = (RotationLane, CredentialLane)
    wired = joined(lanes, ages=DueAges(client_of(settings), clock()))
    _work, finished = rotate(wired, clock, settings)
    assert finished
    new = held(settings, bitwarden).reveal()
    assert new != MADE_UP_CREDENTIAL
    before = len(landlord.places)

    container.replaced()
    clock.later(settings.value_of(CREDENTIAL_CHECK_EVERY))
    Runner(wired, clock).one_pass()

    assert landlord.places[before:] == [new]
    assert container.file.read_text() == new


def test_a_rotation_and_a_put_back_never_place_at_once(
    joined, settings, clock, landlord, container, bitwarden
):
    """The rotation's work steps on while the landlord is placing the older value again: its switch
    waits, and the rotation still ends with the new value placed."""
    lanes = (RotationLane, CredentialLane)
    wired = joined(lanes, ages=DueAges(client_of(settings), clock()))
    during, placed_by_then = [], []

    def steps_meanwhile():
        if not during:
            [work] = wired.works.works()
            during.extend(wired.orchestrator.step(work, clock()).kind for _ in range(60))
            # The switch has been asked for by now, and its first wait ends here.
            clock.later(SETTLES)
            during.extend(wired.orchestrator.step(work, clock()).kind for _ in range(5))
            placed_by_then.extend(landlord.places)

    landlord.after = steps_meanwhile

    _work, finished = rotate(wired, clock, settings)

    assert finished
    assert during[-1] is StepKind.WAITING
    assert placed_by_then == [MADE_UP_CREDENTIAL]
    new = held(settings, bitwarden).reveal()
    assert landlord.places == [MADE_UP_CREDENTIAL, new]
    assert container.file.read_text() == new
