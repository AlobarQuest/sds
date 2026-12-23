"""House rule 2: a secret SDS makes is rotated once it's past its age."""

from sds.identity_and_secrets.inventory import RECORD_PASSWORD
from sds.instance.instance_secrets import client_of
from tests.instance.run.test_rotation_wired import DueAges


def test_house_rule_2_the_records_password_past_its_age_is_rotated(
    wired_with, run, rotated, settings, clock
):
    wired = wired_with(ages=DueAges(client_of(settings), clock(), secret=RECORD_PASSWORD))

    work, finished = run(wired)
    assert finished
    rotated(work)
