"""Rule 27 at Release: the write names exactly the candidate Verify checked in this round, and its
base. A reply of an earlier round never answers this round's call, and a reply about another
candidate or verified commit is couldn't check. Through a pull request, what's put live is matched
by its files: the merge commit's tree must be the candidate's, or the work is stuck and nothing is
said to be live."""

import pytest

from sds.modules.github import put_call
from sds.modules.github.write_answers import Put, PutAnswer
from sds.orchestrator.entries import Outcome
from sds.release.stage import PUT, TREE_MISMATCH_LINE, CouldntCheckError
from tests.release.conftest import (
    ANSWERS,
    BASE,
    COMMIT,
    EARLIER_BASE,
    EARLIER_COMMIT,
    WORK,
    AtRelease,
    put_reply,
)

MERGE = "6" * 40
TREE = "7" * 40
OTHER_TREE = "8" * 40


def merged(tree=TREE, candidate_tree=TREE):
    answer = PutAnswer("made-up", Put.MERGED, MERGE, tree=tree, candidate_tree=candidate_tree)
    return put_reply(answer)


def test_rule_27_the_ask_names_this_rounds_candidate_and_its_base():
    returned = AtRelease(round=2).run()
    assert returned.call is not None
    assert put_call.asked(returned.call.ask) == (COMMIT, BASE)


def test_rule_27_an_earlier_rounds_reply_never_answers_this_rounds_call():
    reply = put_reply(ANSWERS["done"], EARLIER_COMMIT, EARLIER_BASE)
    returned = AtRelease(round=2).reply(reply, round=1).run()
    assert returned.call is not None
    assert put_call.asked(returned.call.ask) == (COMMIT, BASE)


@pytest.mark.parametrize(
    ("candidate", "verified"),
    [
        (EARLIER_COMMIT, BASE),
        (COMMIT, EARLIER_BASE),
        (BASE, COMMIT),
        (EARLIER_COMMIT, EARLIER_BASE),
    ],
)
def test_rule_27_a_reply_about_another_candidate_or_base_is_couldnt_check(candidate, verified):
    reply = put_reply(ANSWERS["done"], candidate, verified)
    raised = AtRelease(round=2).reply(reply).raised(CouldntCheckError)
    assert str(raised).startswith(f"{WORK}: Release couldn't check the write's reply")
    assert EARLIER_COMMIT not in str(raised)


def test_rule_27_a_later_rounds_reply_never_answers_an_earlier_rounds_call():
    returned = AtRelease(round=1).reply(put_reply(ANSWERS["done"]), round=2).run()
    assert returned.call is not None
    assert put_call.asked(returned.call.ask) == (COMMIT, BASE)


def test_rule_27_a_merge_whose_tree_is_the_candidates_names_the_merge_commit_as_live():
    returned = AtRelease().reply(merged()).run()
    assert returned.outcome is Outcome.DONE
    assert MERGE in returned.line
    assert COMMIT not in returned.line


def test_rule_27_a_merge_whose_tree_isnt_the_candidates_is_stuck_and_nothing_is_live():
    returned = AtRelease().reply(merged(tree=OTHER_TREE)).run()
    assert (returned.outcome, returned.stuck_on, returned.line) == (
        Outcome.STUCK,
        PUT,
        TREE_MISMATCH_LINE,
    )
    assert MERGE not in returned.line
