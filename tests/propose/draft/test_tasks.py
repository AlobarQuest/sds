"""Propose's tasks for Make: a draft holds them, the reader gives them beside the proposal version,
and the version's content, which its fingerprint covers, never holds them (D-112)."""

from sds.propose.draft import Drafted, ToTheWarden
from sds.propose.proposal_version import PARTS, fingerprint
from tests.propose.draft.conftest import LIMIT, items, read, reply

TASKS = ["Write the invoices page.", "Link it from the menu."]


def test_a_drafted_reply_gives_its_tasks_in_their_order():
    answer = read(reply(tasks=TASKS))
    assert type(answer) is Drafted
    assert answer.tasks == tuple(TASKS)


def test_the_tasks_are_no_part_of_the_version_or_its_fingerprint():
    first = read(reply(tasks=TASKS))
    second = read(reply(tasks=["Do it all in one go."]))
    assert type(first) is Drafted and type(second) is Drafted
    assert "tasks" not in PARTS
    assert first.version == second.version
    assert fingerprint(first.version) == fingerprint(second.version)


def test_a_draft_over_the_size_limit_comes_to_the_warden_whatever_its_tasks():
    assert type(read(reply(may_touch=items(LIMIT + 1), tasks=[]))) is ToTheWarden
