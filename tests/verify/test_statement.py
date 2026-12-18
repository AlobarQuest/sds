"""Verify's check that a candidate's statement names only what its proposal version may touch, and
names a setting only with its value in that version."""

from typing import Any

import pytest

from sds.checks.result import Answer, Result
from sds.make.candidate import Candidate, CandidateRefusedError
from sds.propose.proposal_version import ProposalVersion
from sds.propose.setting_value import SettingValue
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.verify.statement import CHECK, NoStatement, check_statement

FILE, SETTING, DATABASE = ItemKind.FILE_PATH, ItemKind.SETTING, ItemKind.DATABASE

COMMIT, BASE = "a" * 40, "b" * 40

# Distinctive, so a test can show it never appears in a result.
ON_LIST = "zz_on_list_marker_q5"
OFF_LIST = "zz_off_list_marker_q6"


def version_of(
    may_touch: WhatItMayTouch, settings: tuple[SettingValue, ...] | None = None
) -> ProposalVersion:
    """A version that may touch `may_touch`, with `settings`, or a value for every setting on it."""
    if settings is None:
        settings = tuple(
            SettingValue(name=item, value="50") for kind, item in may_touch.items if kind is SETTING
        )
    return ProposalVersion(
        restatement="show fifty invoices a page",
        what_would_change="a setting",
        may_touch=may_touch,
        client="client-1",
        member="member-1",
        what_the_client_sees="fifty invoices a page",
        settings=settings,
    )


APPROVED = version_of(
    WhatItMayTouch(
        (
            (FILE, "app/menu.py"),
            (SETTING, "PAGE_SIZE"),
            (SETTING, ON_LIST),
            (DATABASE, "app"),
        )
    )
)


def stating(*items: tuple[ItemKind, str]) -> Candidate:
    return Candidate(statement=items)


def result_of(outcome: Result | NoStatement) -> Result:
    assert isinstance(outcome, Result)
    return outcome


def fields(result: Result) -> tuple[str, ...]:
    return (result.check, result.reason, result.examined, *result.notes, str(result))


def test_a_statement_all_on_the_list_passes_with_the_count():
    candidate = stating((SETTING, "PAGE_SIZE"), (DATABASE, "app"))
    result = result_of(check_statement(APPROVED, candidate))
    assert result.answer is Answer.PASSED
    assert result.check == CHECK
    assert result.examined == "2 statement items, against 3 approved settings and databases"


def test_a_statement_with_a_commit_is_compared_too():
    candidate = Candidate(commit=COMMIT, base=BASE, statement=((SETTING, "PAGE_SIZE"),))
    result = result_of(check_statement(APPROVED, candidate))
    assert result.answer is Answer.PASSED
    assert result.examined == "1 statement items, against 3 approved settings and databases"


def test_one_item_off_the_list_fails_with_the_count():
    candidate = stating((SETTING, "PAGE_SIZE"), (SETTING, OFF_LIST))
    result = result_of(check_statement(APPROVED, candidate))
    assert result.answer is Answer.FAILED
    assert result.reason == "statement items that aren't on what it may touch: 1"
    assert result.examined == "2 statement items, against 3 approved settings and databases"


def test_every_item_off_the_list_is_counted():
    candidate = stating((SETTING, OFF_LIST), (DATABASE, OFF_LIST), (DATABASE, "zz-other"))
    result = result_of(check_statement(APPROVED, candidate))
    assert result.answer is Answer.FAILED
    assert result.reason == "statement items that aren't on what it may touch: 3"


def test_a_database_to_migrate_off_the_list_fails_alone():
    result = result_of(check_statement(APPROVED, stating((DATABASE, "zz-other"))))
    assert result.answer is Answer.FAILED
    assert result.reason == "statement items that aren't on what it may touch: 1"


def test_an_approved_item_the_statement_doesnt_name_isnt_a_failure():
    result = result_of(
        check_statement(
            APPROVED,
            stating(
                (DATABASE, "app"),
            ),
        )
    )
    assert result.answer is Answer.PASSED


def test_a_setting_isnt_covered_by_a_database_of_the_same_name():
    approved = version_of(WhatItMayTouch(((DATABASE, "orders"),)))
    result = result_of(
        check_statement(
            approved,
            stating(
                (SETTING, "orders"),
            ),
        )
    )
    assert result.answer is Answer.FAILED
    assert result.examined == "1 statement items, against 1 approved settings and databases"


def test_a_database_isnt_covered_by_a_setting_of_the_same_name():
    approved = version_of(WhatItMayTouch(((SETTING, "orders"),)))
    result = result_of(
        check_statement(
            approved,
            stating(
                (DATABASE, "orders"),
            ),
        )
    )
    assert result.answer is Answer.FAILED


def test_approved_files_arent_counted_as_settings_or_databases():
    approved = version_of(WhatItMayTouch(((FILE, "orders"), (SETTING, "PAGE_SIZE"))))
    result = result_of(
        check_statement(
            approved,
            stating(
                (SETTING, "PAGE_SIZE"),
            ),
        )
    )
    assert result.examined == "1 statement items, against 1 approved settings and databases"


def test_an_empty_statement_names_no_act_and_isnt_a_result():
    outcome = check_statement(APPROVED, Candidate(commit=COMMIT, base=BASE))
    assert outcome is NoStatement.EMPTY
    assert not isinstance(outcome, (Result, Answer))
    assert not hasattr(outcome, "answer")
    with pytest.raises(TypeError, match="names no act that isn't a file"):
        bool(outcome)


def test_covers_answers_every_kind_a_statement_takes_without_raising():
    # Walks every kind, so a kind added later is pinned too: an item a candidate's statement
    # accepts is one `covers` answers, so the check has no couldn't-check branch.
    taken = 0
    for kind in ItemKind:
        try:
            candidate = stating((kind, OFF_LIST))
        except CandidateRefusedError:
            # A statement refuses only a file's path: the files are the commit's.
            assert kind is ItemKind.FILE_PATH
            continue
        taken += 1
        approved = version_of(WhatItMayTouch(((kind, ON_LIST),)))
        assert approved.may_touch.covers(kind, ON_LIST) is True
        assert approved.may_touch.covers(kind, OFF_LIST) is False
        assert result_of(check_statement(approved, candidate)).answer is Answer.FAILED
        on_list = stating((kind, ON_LIST))
        assert result_of(check_statement(approved, on_list)).answer is Answer.PASSED
    assert taken > 0


def test_no_result_repeats_an_item():
    on_only = stating((SETTING, ON_LIST))
    with_off = stating((SETTING, ON_LIST), (SETTING, OFF_LIST))
    for candidate in (on_only, with_off):
        result = result_of(check_statement(APPROVED, candidate))
        for each in fields(result):
            assert ON_LIST not in each
            assert OFF_LIST not in each


@pytest.mark.parametrize(
    ("approved", "candidate"),
    [
        (APPROVED.may_touch, stating((SETTING, "PAGE_SIZE"))),
        (APPROVED.content(), stating((SETTING, "PAGE_SIZE"))),
        (None, stating((SETTING, "PAGE_SIZE"))),
        (APPROVED, ((SETTING, "PAGE_SIZE"),)),
        (APPROVED, None),
        (APPROVED, {"statement": ((SETTING, "PAGE_SIZE"),)}),
    ],
)
def test_arguments_of_the_wrong_type_are_refused(approved: Any, candidate: Any):
    with pytest.raises(ValueError, match=r"what is approved|what Make made") as refused:
        check_statement(approved, candidate)
    assert "PAGE_SIZE" not in str(refused.value)


NO_VALUE = "statement settings on the list whose value isn't in the proposal version: "


def test_a_statement_setting_with_its_value_in_the_version_passes():
    approved = version_of(
        WhatItMayTouch(((SETTING, "PAGE_SIZE"),)), (SettingValue(name="PAGE_SIZE", value="50"),)
    )
    result = result_of(check_statement(approved, stating((SETTING, "PAGE_SIZE"))))
    assert result.answer is Answer.PASSED


def test_a_statement_setting_on_the_list_with_no_value_fails_with_the_count():
    approved = version_of(APPROVED.may_touch, (SettingValue(name="PAGE_SIZE", value="50"),))
    result = result_of(
        check_statement(approved, stating((SETTING, "PAGE_SIZE"), (SETTING, ON_LIST)))
    )
    assert result.answer is Answer.FAILED
    assert result.reason == f"{NO_VALUE}1"
    assert result.examined == "2 statement items, against 3 approved settings and databases"
    for each in fields(result):
        assert ON_LIST not in each


def test_a_setting_with_no_value_and_one_off_the_list_are_each_counted():
    approved = version_of(APPROVED.may_touch, ())
    result = result_of(check_statement(approved, stating((SETTING, ON_LIST), (SETTING, OFF_LIST))))
    assert result.answer is Answer.FAILED
    assert result.reason == (f"statement items that aren't on what it may touch: 1; {NO_VALUE}1")
    for each in fields(result):
        assert ON_LIST not in each
        assert OFF_LIST not in each


def test_a_database_item_needs_no_value():
    approved = version_of(APPROVED.may_touch, ())
    result = result_of(check_statement(approved, stating((DATABASE, "app"))))
    assert result.answer is Answer.PASSED
