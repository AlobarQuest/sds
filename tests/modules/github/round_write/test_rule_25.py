"""Rule 25, the round's write: the module acts only on what the ask names. It reads out only the
launch the ask names, writes only on the ask's base with the ask's message, on the ask's round's
branch, and its reply is about the ask's work, round, launch, base, and branch."""

import json

from sds.modules.github.branch_writer import round_branch
from sds.modules.github.round_write import RoundWrite
from sds.modules.github.round_write_call import reply
from tests.modules.github.branch.conftest import BASE, Round
from tests.modules.github.round_write.conftest import ASKED, LAUNCH, github_ready, read


def test_rule_25_the_module_reads_out_only_the_launch_asked(write_from, github):
    github_ready(github)
    _, read_out = write_from(read())
    assert read_out.asked == [LAUNCH]


def test_rule_25_the_write_is_on_the_asks_base_branch_and_message(write_from, github):
    github_ready(github)
    write_from(read())
    (commit,) = Round.body(github, Round.COMMITS)
    (ref,) = Round.body(github, Round.REFS)
    assert (commit["parents"], commit["message"]) == ([BASE], ASKED.message)
    assert ref["ref"] == f"refs/heads/{round_branch(ASKED.work, ASKED.round)}"


def test_rule_25_the_reply_is_about_the_asks_work_round_launch_base_and_branch(write_from, github):
    github_ready(github)
    answer, _ = write_from(read())
    body = json.loads(reply(ASKED, answer))
    assert answer.answer is RoundWrite.WRITTEN
    about = (body["work"], body["round"], body["launch"], body["base"])
    assert about == (ASKED.work, ASKED.round, ASKED.launch, ASKED.base)
    assert "message" not in body
    assert body["branch"] == round_branch(ASKED.work, ASKED.round)
