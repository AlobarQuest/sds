"""Rule 16, over a restart: once a rotation has ended, however it ended, its other value is refused
again, and the put-back works with the one the secret holds."""

import pytest

from sds.instance.credential_settings import CREDENTIAL_CHECK_EVERY
from tests.instance.run.rotation_finishes.conftest import MAIN, OLD, TEMPORARY


@pytest.mark.parametrize("when", ["before its last step", "after it ended"])
def test_rule_16_the_old_value_is_refused_after_a_rotation_ended_over_a_restart(rotating, when):
    if when == "before its last step":
        # The temporary secret is deleted, and the old value's copy isn't yet.
        rotating.passes(until=lambda: rotating.copies and not rotating.temporaries(TEMPORARY))
    else:
        assert rotating.passes()
    rotating.restart()

    assert rotating.passes()

    new = rotating.main
    assert new != OLD
    assert rotating.credential.opens(new) and not rotating.credential.opens(OLD)
    rotating.restart()
    assert rotating.credential.opens(new) and not rotating.credential.opens(OLD)


@pytest.mark.parametrize("restarts", [True, False], ids=["restarted", "not restarted"])
def test_rule_16_a_rotation_closed_with_the_new_value_placed_goes_back_to_the_secrets(
    rotating, settings, restarts
):
    """The secret never took the new value, so once the Warden closed the work the new value is the
    one that's refused, and the put-back places the secret's."""
    rotating.refused = {MAIN}
    rotating.passes(until=lambda: len(rotating.switches()) == 3)
    new = rotating.holds
    assert new != OLD
    before = list(rotating.landlord.places)
    if restarts:
        rotating.restart()
    rotating.runner.one_pass()
    assert rotating.landlord.places == before
    assert rotating.reaches()

    rotating.close()
    assert rotating.passes()
    rotating.later(settings.value_of(CREDENTIAL_CHECK_EVERY))
    rotating.passes(1)

    assert rotating.main == rotating.holds == OLD
    assert rotating.reaches()
    assert rotating.credential.opens(OLD) and not rotating.credential.opens(new)
