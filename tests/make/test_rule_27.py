"""Rule 27: Release puts live the exact candidate Verify checked, matched by fingerprint. The
fingerprint covers the commit, the base, and every statement item, and not the order Make found
the items in."""

import hashlib
from dataclasses import replace

import pytest

from sds.identity_and_secrets.values import Fingerprint
from sds.make.candidate import Candidate
from sds.propose.what_it_may_touch import ItemKind

COMMIT = "c0ffee" + "0" * 34
BASE = "ba5e" + "1" * 36
OTHER = "f" * 40
CANDIDATE = Candidate(
    commit=COMMIT,
    base=BASE,
    statement=(
        (ItemKind.SETTING, "PAGE_SIZE"),
        (ItemKind.DATABASE, 'app: "é", \U0001f600'),
        (ItemKind.SETTING, "MAIL_FROM"),
    ),
)


def test_rule_27_the_encoding_is_the_one_stated():
    expected = (
        '{"commit":"' + COMMIT + '","base":"' + BASE + '","statement":['
        '["a database","app: \\"é\\", \U0001f600"],'
        '["a named setting","MAIL_FROM"],'
        '["a named setting","PAGE_SIZE"]]}'
    )
    assert CANDIDATE.encoding() == expected
    sha256 = hashlib.sha256(expected.encode()).hexdigest()
    assert CANDIDATE.fingerprint() == Fingerprint(sha256)


def test_rule_27_a_missing_commit_and_base_are_null():
    candidate = Candidate(statement=((ItemKind.SETTING, "PAGE_SIZE"),))
    assert candidate.encoding() == (
        '{"commit":null,"base":null,"statement":[["a named setting","PAGE_SIZE"]]}'
    )


def test_rule_27_an_empty_statement_is_an_empty_list():
    candidate = Candidate(commit=COMMIT, base=BASE)
    assert (
        candidate.encoding() == '{"commit":"' + COMMIT + '","base":"' + BASE + '","statement":[]}'
    )


@pytest.mark.parametrize(
    "change",
    [
        {"commit": OTHER},
        {"base": OTHER},
        {"statement": CANDIDATE.statement[:2]},
        {"statement": (*CANDIDATE.statement, (ItemKind.DATABASE, "reports"))},
        {"statement": ((ItemKind.DATABASE, "PAGE_SIZE"), *CANDIDATE.statement[1:])},
        {"statement": ((ItemKind.SETTING, "PAGE_SIZE "), *CANDIDATE.statement[1:])},
    ],
)
def test_rule_27_a_change_to_the_commit_the_base_or_an_item_changes_the_fingerprint(change):
    assert replace(CANDIDATE, **change).fingerprint() != CANDIDATE.fingerprint()


def test_rule_27_the_same_items_in_another_order_give_the_same_fingerprint():
    reordered = replace(CANDIDATE, statement=tuple(reversed(CANDIDATE.statement)))
    assert reordered.fingerprint() == CANDIDATE.fingerprint()
    assert reordered.encoding() == CANDIDATE.encoding()


def test_rule_27_the_fingerprint_is_derived_each_time_and_never_stored():
    assert [field for field in vars(CANDIDATE)] == ["commit", "base", "statement"]


def test_rule_27_a_fixed_candidate_s_fingerprint_never_moves():
    """Pinned before the encoding moved onto `compact_text`: the record names fingerprints like it.
    The statement is given out of order."""
    candidate = Candidate(
        commit=COMMIT,
        base=BASE,
        statement=(
            (ItemKind.SETTING, "PAGE_SIZE"),
            (ItemKind.DATABASE, "café ☕"),
            (ItemKind.DATABASE, "app"),
        ),
    )
    assert candidate.fingerprint() == Fingerprint(
        "b38b731cb8899a11498f123a80c4bbb2e39eba5649e7757db91fcf01192176df"
    )
