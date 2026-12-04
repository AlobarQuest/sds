"""Rule 30: a candidate is checked before it's kept. Each refused shape is refused by name, and the
refusal repeats nothing it was given."""

import pytest

from sds.make.candidate import Candidate, CandidateRefusedError
from sds.propose.what_it_may_touch import ItemKind

COMMIT = "c0ffee" + "0" * 34
BASE = "ba5e" + "1" * 36
SETTING = (ItemKind.SETTING, "PAGE_SIZE")
DATABASE = (ItemKind.DATABASE, "app")
# Joined when it's read, so a refusal that repeats it can be found.
GIVEN = "given-" + "value-made-up"


@pytest.mark.parametrize(
    ("commit", "base", "why"),
    [
        (COMMIT.upper(), BASE, "commit is 40 lowercase hex characters"),
        (COMMIT[:-1], BASE, "commit is 40 lowercase hex characters"),
        (f"{COMMIT}\n", BASE, "commit is 40 lowercase hex characters"),
        (GIVEN, BASE, "commit is 40 lowercase hex characters"),
        (COMMIT, GIVEN, "base is 40 lowercase hex characters"),
        (COMMIT, 7, "base is 40 lowercase hex characters"),
        (COMMIT, None, "a commit and its base, or neither"),
        (None, BASE, "a commit and its base, or neither"),
        (COMMIT, COMMIT, "commit is its own base"),
    ],
)
def test_rule_30_a_commit_and_base_of_the_wrong_shape_are_refused(commit, base, why):
    with pytest.raises(CandidateRefusedError, match=why) as refused:
        Candidate(commit=commit, base=base, statement=(SETTING,))
    assert GIVEN not in str(refused.value)


@pytest.mark.parametrize(
    ("statement", "why"),
    [
        ([SETTING], "statement isn't a list"),
        ((SETTING, SETTING), "names an item twice"),
        ((SETTING, (ItemKind.FILE_PATH, "app/menu.py")), "item 2, names a file"),
        ((SETTING, (ItemKind.FILE_PATH, "app/")), "item 2, names a file"),
        (((GIVEN, "PAGE_SIZE"),), "item 1, isn't of a declared kind"),
        (((ItemKind.SETTING,),), "item 1, isn't a kind and an item"),
        ((SETTING, [ItemKind.DATABASE, "app"]), "item 2, isn't a kind and an item"),
        (((ItemKind.SETTING, ""),), "item 1, a named setting, is blank"),
        (((ItemKind.DATABASE, "  "),), "item 1, a database, is blank"),
        (((ItemKind.DATABASE, 7),), "item 1, a database, is blank or isn't text"),
        (((ItemKind.DATABASE, f"{GIVEN}\ud800"),), "isn't text that UTF-8 can encode"),
    ],
)
def test_rule_30_a_statement_of_the_wrong_shape_is_refused(statement, why):
    with pytest.raises(CandidateRefusedError, match=why) as refused:
        Candidate(commit=COMMIT, base=BASE, statement=statement)
    assert GIVEN not in str(refused.value)


def test_rule_30_a_candidate_that_holds_nothing_is_refused():
    """Making nothing is Make's nothing-needed line (rule 6), never an empty candidate."""
    with pytest.raises(CandidateRefusedError, match="a commit, a statement, or both"):
        Candidate(commit=None, base=None, statement=())


@pytest.mark.parametrize(
    ("commit", "base", "statement"),
    [(COMMIT, BASE, ()), (None, None, (SETTING,)), (COMMIT, BASE, (DATABASE, SETTING))],
)
def test_rule_30_a_commit_and_base_a_statement_or_both_are_taken(commit, base, statement):
    candidate = Candidate(commit=commit, base=base, statement=statement)
    assert (candidate.commit, candidate.base, candidate.statement) == (commit, base, statement)
