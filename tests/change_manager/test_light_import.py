"""The caller imports light: none of the instance's web framework, the record, Decide, or the
orchestrator comes with it, so Change Manager's image needs none of them."""

import json
import subprocess
import sys

HEAVY = ("fastapi", "starlette", "sds.record", "sds.orchestrator", "sds.decide")

WHAT_IT_PULLS_IN = """
import json, sys
import sds.change_manager.caller
print(json.dumps(sorted(sys.modules)))
"""


def test_the_caller_pulls_in_no_web_framework_record_decide_or_orchestrator():
    ran = subprocess.run(
        [sys.executable, "-c", WHAT_IT_PULLS_IN], capture_output=True, text=True, timeout=60
    )
    assert ran.returncode == 0, ran.stderr[-500:]
    loaded = json.loads(ran.stdout)
    assert "sds.change_manager.caller" in loaded
    heavy = [
        name for name in loaded if name in HEAVY or name.startswith(tuple(f"{h}." for h in HEAVY))
    ]
    assert heavy == []
