"""Rule 33, the landlord's image's part: everything an instance runs is pinned. The landlord starts
every launch an instance runs, so its own image is built only from images pinned by digest, as the
image pins check reads them.

The landlord's image isn't built (R3b), so this fails until it is, and `recorded_failures.toml`
lists it.
"""

from pathlib import Path

from sds.checks.image_pins_check import DOCKERFILE, IMAGES_DIRECTORY, check_image_pins
from sds.checks.result import Answer
from sds.checks.run_check import run_check

ROOT = Path(__file__).parents[4]


def test_rule_33_the_landlords_image_is_built_from_images_pinned_by_digest():
    assert (ROOT / IMAGES_DIRECTORY / "landlord" / DOCKERFILE).is_file()
    checked = run_check("image pins", lambda: check_image_pins(ROOT))

    assert checked.answer is Answer.PASSED, checked.reason
