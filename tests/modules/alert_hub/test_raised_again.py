"""A key raised again: the one stated shape of the segment a held change's key ends in."""

import pytest

from sds.modules.alert_hub.alert import raised_again
from sds.modules.alert_hub.answers import Send


@pytest.mark.parametrize("count", [0, None])
def test_no_count_leaves_the_key_as_it_is(count):
    assert raised_again("sds:work:w:held", count) == "sds:work:w:held"


def test_a_count_ends_the_key_in_its_segment():
    assert raised_again("sds:work:w:held", 1001) == "sds:work:w:held:r1001"


@pytest.mark.parametrize("count", [-1, True, 1.0])
def test_a_count_that_isnt_a_whole_number_from_zero_is_refused(count):
    with pytest.raises(ValueError):
        raised_again("sds:work:w:held", count)


@pytest.mark.parametrize(
    "key",
    [
        "sds:work:w:held:r1",
        "sds:work:w:held:r1001",
        "sds:work:w:held:r2d2",
        "sds:work:w:held:r1x",
        "sds:work:w:held:r1-2",
        "sds:work:w:held:r1x:r2",
        "sds:work:w:release:held",
        "r2d2:sds:work:w:held",
    ],
)
def test_a_segment_only_starting_as_a_raised_again_segment_is_part_of_a_name(
    sender, hub, made, key
):
    assert sender.send(made.alert(key=key)).answer is Send.SENT
    assert hub.sent[0].json["key"] == key
