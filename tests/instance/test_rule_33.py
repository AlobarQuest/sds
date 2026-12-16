"""Rule 33: everything an instance runs is pinned, by fingerprint, to a reviewed version.

What this holds: the Python dependencies an instance runs, this repository's direct requirements
and everything `uv.lock` holds, are pinned by version and by a sha256 hash, as the pins check reads
them; and every image the instance's and Change Manager's images are built from, and every action a
workflow uses, are pinned by digest or by full commit id, as the image pins check reads them; and
the Claude Code CLI the instance's image installs is pinned by version and sha256. What
it doesn't hold yet: what makes a version reviewed.
"""

import re
from pathlib import Path

from sds.checks.image_pins_check import check_image_pins
from sds.checks.pins_check import check_pins
from sds.checks.result import Answer
from sds.checks.run_check import run_check
from sds.modules.model_station.claude_subscription import CLI

ROOT = Path(__file__).parents[2]


def test_rule_33_this_tree_pins_its_python_dependencies_by_version_and_hash():
    checked = run_check("pins", lambda: check_pins(ROOT))

    assert checked.answer is Answer.PASSED, checked.reason


def test_rule_33_this_tree_pins_its_base_images_and_actions_by_digest_and_commit():
    checked = run_check("image pins", lambda: check_image_pins(ROOT))

    assert checked.answer is Answer.PASSED, checked.reason


def test_rule_33_the_instance_image_pins_the_claude_cli_by_version_and_checksum():
    dockerfile = (ROOT / "images" / "instance" / "Dockerfile").read_text()
    added = re.search(
        r"ADD --checksum=sha256:[0-9a-f]{64} --chmod=0755 \\\n\s+(?P<url>\S+) \\\n\s+(?P<to>\S+)",
        dockerfile,
    )

    assert added is not None
    assert re.search(r"/claude-code-releases/\d+\.\d+\.\d+/linux-x64/claude$", added["url"])
    assert added["to"] == CLI
