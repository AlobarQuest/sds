"""Rule 33: everything an instance runs is pinned, by fingerprint, to a reviewed version.

What this holds: the Python dependencies an instance runs, this repository's direct requirements
and everything `uv.lock` holds, are pinned by version and by a sha256 hash, as the pins check reads
them; and every image the instance's and Change Manager's images are built from, and every action a
workflow uses, are pinned by digest or by full commit id, as the image pins check reads them. What
it doesn't hold yet: what makes a version reviewed.
"""

from pathlib import Path

from sds.checks.image_pins_check import check_image_pins
from sds.checks.pins_check import check_pins
from sds.checks.result import Answer
from sds.checks.run_check import run_check

ROOT = Path(__file__).parents[2]


def test_rule_33_this_tree_pins_its_python_dependencies_by_version_and_hash():
    checked = run_check("pins", lambda: check_pins(ROOT))

    assert checked.answer is Answer.PASSED, checked.reason


def test_rule_33_this_tree_pins_its_base_images_and_actions_by_digest_and_commit():
    checked = run_check("image pins", lambda: check_image_pins(ROOT))

    assert checked.answer is Answer.PASSED, checked.reason
