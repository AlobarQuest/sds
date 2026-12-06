"""Change Manager's settings and application load light: none of the record, Decide, the
orchestrator's conveyor, the client's paths, or the instance's health comes with them, so Change
Manager's image needs none of them."""

import json
import subprocess
import sys

HEAVY = (
    "sds.record",
    "sds.decide",
    "sds.orchestrator.conveyor",
    "sds.instance.web.client_paths",
    "sds.instance.web.health",
)
LOADED = ("sds.change_manager.settings", "sds.change_manager.application")

WHAT_THEY_PULL_IN = """
import json, sys
import sds.change_manager.settings
import sds.change_manager.application
print(json.dumps(sorted(sys.modules)))
"""


def test_settings_and_application_pull_in_no_record_decide_conveyor_client_paths_or_health():
    ran = subprocess.run(
        [sys.executable, "-c", WHAT_THEY_PULL_IN], capture_output=True, text=True, timeout=60
    )
    assert ran.returncode == 0, ran.stderr[-500:]
    loaded = json.loads(ran.stdout)
    assert set(LOADED) <= set(loaded)
    heavy = [
        name for name in loaded if name in HEAVY or name.startswith(tuple(f"{h}." for h in HEAVY))
    ]
    assert heavy == []
