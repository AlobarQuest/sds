from collections.abc import Mapping

import pytest

from sds.checks.result import Answer
from sds.instance.compare_settings import compare_settings
from sds.instance.kinds import Choices, Switch, WholeNumber, WholeNumberOrNone

HIDDEN = "hidden-9f3a"
RANGE = {"lowest": 1, "highest": 5, "zero_allowed": True}
LIMIT = WholeNumber(name="limit", meaning="How many.", **RANGE)
HOLD = WholeNumberOrNone(name="hold", meaning="How long.", **RANGE)
DAYS = Choices(name="days", meaning="Which.", allowed=frozenset({"mon", "tue"}), none_allowed=True)
RESTARTS = Switch(name="restarts", meaning="Whether.")
RECORDED = {"limit": 1, "hold": "none", "days": ["tue", "mon"], "restarts": False}


@pytest.fixture
def in_use(read):
    text = 'limit = 1\nhold = "none"\ndays = ["mon", "tue"]\nrestarts = false\n'
    return read(text, LIMIT, HOLD, DAYS, RESTARTS)


def test_settings_that_the_record_says_are_passed(in_use):
    result = compare_settings(in_use, RECORDED)
    assert result.answer is Answer.PASSED
    assert result.examined == "4 settings"


@pytest.mark.parametrize(
    ("name", "recorded"),
    [("limit", 2), ("limit", 99), ("hold", 1), ("days", ["mon"]), ("days", []), ("restarts", True)],
)
def test_a_setting_that_differs_is_failed_and_named(in_use, name, recorded):
    result = compare_settings(in_use, RECORDED | {name: recorded})
    assert result.answer is Answer.FAILED
    assert result.reason == f"{name}: the record says something else"


def test_every_setting_that_differs_is_named(in_use):
    result = compare_settings(in_use, RECORDED | {"limit": 2, "restarts": True})
    assert "limit: " in result.reason and "restarts: " in result.reason


@pytest.mark.parametrize("name", RECORDED)
def test_a_setting_that_the_record_does_not_say_is_failed_and_named(in_use, name):
    recorded = {key: value for key, value in RECORDED.items() if key != name}
    result = compare_settings(in_use, recorded)
    assert result.answer is Answer.FAILED
    assert result.reason == f"{name}: the record doesn't say it"


@pytest.mark.parametrize(("used", "answer"), [(4, Answer.PASSED), (5, Answer.FAILED)])
def test_a_setting_the_record_leaves_out_is_its_default(read, used, answer):
    limit = WholeNumber(name="limit", meaning="How many.", **RANGE, default=4)
    assert compare_settings(read(f"limit = {used}\n", limit), {}).answer is answer


def test_a_setting_that_only_the_record_says_is_failed_and_named(in_use):
    result = compare_settings(in_use, RECORDED | {"extra": HIDDEN})
    assert result.answer is Answer.FAILED
    assert result.reason == "extra: only the record says it"


@pytest.mark.parametrize("name", [HIDDEN, 5, None])
def test_a_recorded_name_that_cannot_be_a_settings_name_is_not_shown(in_use, name):
    result = compare_settings(in_use, RECORDED | {name: 1})
    assert result.answer is Answer.FAILED
    assert result.reason == "a name that only the record says can't be a setting's name"


@pytest.mark.parametrize(
    ("name", "recorded"),
    [
        ("limit", True),
        ("limit", 1.0),
        ("limit", "1"),
        ("limit", None),
        ("hold", None),
        ("days", "mon"),
        ("days", ["mon", "mon"]),
        ("restarts", 0),
        ("restarts", None),
    ],
)
def test_a_recorded_value_that_cannot_be_read_is_couldnt_check_and_named(in_use, name, recorded):
    result = compare_settings(in_use, RECORDED | {name: recorded})
    assert result.answer is Answer.COULDNT_CHECK
    assert result.reason.startswith(f"{name}: what the record says can't be read: it isn't ")


def test_a_difference_outranks_what_cannot_be_read_and_both_are_named(in_use):
    result = compare_settings(in_use, RECORDED | {"limit": 2, "hold": HIDDEN})
    assert result.answer is Answer.FAILED
    assert "limit: " in result.reason and "hold: " in result.reason


class Broken(Mapping):
    def __init__(self, error):
        self.error = error

    def __getitem__(self, key):
        raise self.error

    def __iter__(self):
        return iter(RECORDED)

    def __len__(self):
        return len(RECORDED)


@pytest.mark.parametrize(
    "recorded",
    [None, "", [], [("limit", 1)], Broken(OSError(HIDDEN)), Broken(KeyError(HIDDEN))],
)
def test_a_record_that_cannot_be_read_is_couldnt_check(in_use, recorded):
    result = compare_settings(in_use, recorded)
    assert result.answer is Answer.COULDNT_CHECK
    assert result.reason.startswith("the record's settings can't be read: ")
    assert HIDDEN not in result.reason


@pytest.mark.parametrize("settings", [None, {}, RECORDED])
def test_settings_that_were_not_read_are_couldnt_check(settings):
    result = compare_settings(settings, RECORDED)
    assert result.answer is Answer.COULDNT_CHECK
    assert result.reason == "the settings in use can't be read"


def test_no_settings_at_all_is_couldnt_check(read):
    assert compare_settings(read(""), {}).answer is Answer.COULDNT_CHECK


@pytest.mark.parametrize("name", RECORDED)
@pytest.mark.parametrize("recorded", [HIDDEN, [HIDDEN], {HIDDEN: HIDDEN}])
def test_the_answer_does_not_hold_a_value(in_use, name, recorded):
    assert HIDDEN not in str(compare_settings(in_use, RECORDED | {name: recorded}))


def test_the_comparison_does_not_block(in_use):
    compare_settings(in_use, {})
    assert in_use.value_of(LIMIT) == 1
