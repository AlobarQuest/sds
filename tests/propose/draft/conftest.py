"""A made-up model's reply, and the reader called the way a caller calls it."""

import json

from sds.propose.draft import read_draft

CLIENT = "client-1"
MEMBER = "member-1"
LIMIT = 3
# Put in a refused draft, and looked for in the refusal.
WORDS = "words-of-a-refused-draft"


def parts(**changed: object) -> dict[str, object]:
    """A draft's parts that make a proposal version, with `changed` in place of any."""
    given: dict[str, object] = {
        "restatement": "Add a page that lists the open invoices.",
        "what_would_change": "A new page, and a link to it from the menu.",
        "may_touch": [["a file path in the member", "app/pages/invoices.py"]],
        "what_the_client_sees": "An invoices page.",
        "breaks_asked_for": [],
        "follow_ups": [],
        "tasks": ["Write the invoices page, and link it from the menu."],
    }
    return given | changed


def reply(**changed: object) -> str:
    return json.dumps(parts(**changed))


def flag(case: object) -> str:
    return json.dumps({"comes_to_the_warden": case})


def items(count: int) -> list[list[str]]:
    return [["a file path in the member", f"app/page_{number}.py"] for number in range(count)]


def read(text: object, limit: int = LIMIT):
    return read_draft(text, client=CLIENT, member=MEMBER, size_limit=limit)
