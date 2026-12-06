"""Change Manager's settings, application, and sign-in load light: none of the record, Decide, the
orchestrator's conveyor, the client's paths, the instance's health, the modules, or SQLAlchemy comes
with them, so Change Manager's image needs none of them."""

import json
import subprocess
import sys

HEAVY = (
    "sds.record",
    "sds.decide",
    "sds.orchestrator.conveyor",
    "sds.instance.web.client_paths",
    "sds.instance.web.health",
    "sds.modules",
    "sqlalchemy",
)
LOADED = (
    "sds.change_manager.settings",
    "sds.change_manager.application",
    "sds.change_manager.json_object",
    "sds.change_manager.pending_sign_ins",
    "sds.change_manager.sessions",
    "sds.change_manager.sign_in_parts",
    "sds.change_manager.sign_in",
    "sds.change_manager.caller",
    "sds.change_manager.reading",
    "sds.change_manager.page_text",
    "sds.change_manager.pages",
    "sds.change_manager.answer_form",
    "sds.change_manager.page_routes",
)

WHAT_THEY_PULL_IN = """
import json, sys
import sds.change_manager.settings
import sds.change_manager.application
import sds.change_manager.json_object
import sds.change_manager.pending_sign_ins
import sds.change_manager.sign_in_parts
import sds.change_manager.sign_in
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
