"""A proposal version that may touch two settings, a file, and a database, and the settings' values.

Each name and value holds `WORDS`, so a test can show that no refusal repeats one.
"""

from sds.propose.proposal_version import ProposalVersion
from sds.propose.setting_value import SettingValue
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch

WORDS = "zz-words-q7"
FIRST = f"PAGE_SIZE-{WORDS}"
SECOND = f"THEME-{WORDS}"
A_FILE = f"app/{WORDS}.py"
A_DATABASE = f"app-{WORDS}"

MAY_TOUCH = WhatItMayTouch(
    (
        (ItemKind.FILE_PATH, A_FILE),
        (ItemKind.SETTING, FIRST),
        (ItemKind.SETTING, SECOND),
        (ItemKind.DATABASE, A_DATABASE),
    )
)
SETTINGS = (
    SettingValue(name=FIRST, value=f"50-{WORDS}"),
    SettingValue(name=SECOND, value=f"dark-{WORDS}"),
)


def version(**changed):
    parts = {
        "restatement": "Show fifty invoices a page, in the dark theme.",
        "what_would_change": "Two settings.",
        "may_touch": MAY_TOUCH,
        "client": "client-1",
        "member": "member-1",
        "what_the_client_sees": "Fifty invoices a page, dark.",
        "settings": SETTINGS,
    }
    return ProposalVersion(**(parts | changed))
