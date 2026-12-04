"""The arrival checks the paths share: a cap, a field that's wrong or blank, a character the record
can't keep. Each gives the first that fails, by name, and never the value."""

from sds.intake.answers import Refusal, Taken
from sds.intake.keeping import (
    a_character_it_cant_keep,
    over_a_cap,
    wrong_or_blank,
)


def test_over_a_cap_names_the_first_text_over_its_cap():
    found = over_a_cap(("name", "short", 8), ("text", "a" * 9, 8), ("member", "b" * 9, 8))
    assert found is not None
    assert found.taken is Taken.REFUSED
    assert found.refusal is Refusal.CANT_BE_KEPT
    assert found.reason == f"{Refusal.CANT_BE_KEPT.value}: its text is over 8 bytes"


def test_over_a_cap_counts_bytes_not_characters():
    found = over_a_cap(("text", "é" * 5, 8))
    assert found is not None
    assert found.reason.endswith("its text is over 8 bytes")


def test_over_a_cap_passes_texts_at_their_caps():
    assert over_a_cap(("name", "a" * 8, 8), ("text", "é" * 4, 8)) is None


def test_over_a_cap_skips_a_value_that_isnt_a_str():
    assert over_a_cap(("reason", None, 1), ("name", 12345, 1), ("text", b"ab", 1)) is None


def test_over_a_cap_never_repeats_the_value():
    found = over_a_cap(("text", "sentinel" * 4, 8))
    assert found is not None
    assert "sentinel" not in found.reason


def test_wrong_or_blank_names_the_first_wrong_field():
    assert wrong_or_blank(("its name", True), ("its text", False), ("its time", False)) == (
        "its text is wrong or blank"
    )


def test_wrong_or_blank_is_empty_when_every_field_is_right():
    assert wrong_or_blank(("its name", True), ("its time", True)) == ""


def test_a_character_it_cant_keep_names_the_first_text_holding_one():
    found = a_character_it_cant_keep(("name", "fine"), ("text", "a\x00b"), ("member", "\ud800"))
    assert found is not None
    assert found.taken is Taken.REFUSED
    assert found.refusal is Refusal.CANT_BE_KEPT
    assert found.reason == (
        f"{Refusal.CANT_BE_KEPT.value}: its text holds a character the record can't keep"
    )


def test_a_character_it_cant_keep_finds_half_a_pair():
    found = a_character_it_cant_keep(("member", "a\udc00"))
    assert found is not None
    assert found.reason.endswith("its member holds a character the record can't keep")


def test_a_character_it_cant_keep_passes_texts_a_column_holds():
    assert a_character_it_cant_keep(("name", "plain"), ("text", "é and 🙂")) is None
