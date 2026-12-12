"""Rule 30 at Propose: a setting's value in a proposal version is checked when it's made.

Each refused name or value holds `WORDS`, which no refusal repeats.
"""

import pytest

from sds.propose.setting_value import SettingValue
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from tests.propose.settings.conftest import (
    A_DATABASE,
    A_FILE,
    FIRST,
    MAY_TOUCH,
    SECOND,
    SETTINGS,
    WORDS,
    version,
)

NOT_TEXT = (None, 7, WORDS.encode(), [WORDS])
BLANK = ("", "  ", "\t\n")
# Half of a pair isn't UTF-8, the encoding the fingerprint states.
NOT_UTF_8 = f"{WORDS} \ud800"


def _refusal(make, *args, **kwargs):
    __tracebackhide__ = True
    with pytest.raises(ValueError) as refused:
        make(*args, **kwargs)
    message = str(refused.value)
    assert WORDS not in message, "the refusal repeats what it refused"
    assert refused.value.__cause__ is None
    return message


@pytest.mark.parametrize("part", ["name", "value"])
@pytest.mark.parametrize("bad", (*NOT_TEXT, *BLANK, NOT_UTF_8))
def test_rule_30_a_setting_s_bad_name_or_value_is_refused_by_its_part(part, bad):
    given = {"name": FIRST, "value": f"50-{WORDS}"} | {part: bad}
    assert f"a setting's {part}" in _refusal(SettingValue, **given)


@pytest.mark.parametrize(
    "settings",
    [
        list(SETTINGS),
        SETTINGS[0],
        ((FIRST, f"50-{WORDS}"),),
        ({"name": FIRST, "value": f"50-{WORDS}"},),
        (SETTINGS[0], None),
    ],
    ids=["a list", "one value, not in a tuple", "a pair", "a mapping", "a null among them"],
)
def test_rule_30_settings_that_arent_a_tuple_of_setting_values_are_refused(settings):
    assert "settings" in _refusal(version, settings=settings)


def test_rule_30_a_name_given_twice_is_refused():
    twice = (SETTINGS[0], SettingValue(name=FIRST, value=f"60-{WORDS}"))
    assert "twice" in _refusal(version, settings=twice)


@pytest.mark.parametrize(
    "name",
    [f"PAGE-SIZE-{WORDS}", f"9_{WORDS}", f"PAGE SIZE {WORDS}", f"{WORDS}_" + "X" * 128],
    ids=["a hyphen", "a leading digit", "a space", "too long"],
)
def test_rule_30_a_name_the_landlord_cant_set_is_refused_in_fixed_words(name):
    refusal = _refusal(SettingValue, name=name, value=f"50-{WORDS}")
    assert refusal == "a setting's name isn't one the landlord can set"


@pytest.mark.parametrize(
    "name",
    [f"ANOTHER_{WORDS}", A_FILE, A_DATABASE],
    ids=["on no list", "on it as a file path", "on it as a database"],
)
def test_rule_30_a_name_not_on_what_it_may_touch_as_a_setting_is_refused(name):
    settings = (SettingValue(name=name, value=f"50-{WORDS}"),)
    assert "what it may touch" in _refusal(version, settings=settings)


def test_rule_30_a_setting_on_what_it_may_touch_with_no_value_isnt_refused_here():
    only_one = version(settings=(SETTINGS[1],))
    assert only_one.settings == (SETTINGS[1],)
    assert version(settings=()).settings == ()
    assert MAY_TOUCH.covers(ItemKind.SETTING, FIRST)


def test_rule_30_a_version_with_no_settings_says_none():
    no_settings = version(settings=(), may_touch=WhatItMayTouch(((ItemKind.FILE_PATH, A_FILE),)))
    assert no_settings.content()["settings"] == []
    assert SECOND in {setting.name for setting in SETTINGS}
