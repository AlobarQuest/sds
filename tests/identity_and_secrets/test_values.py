import hashlib

import pytest

from sds.identity_and_secrets.values import SCRUBBED, Fingerprint, SecretValue, scrub


def test_a_fingerprint_is_the_values_sha256(held):
    assert held.fingerprint == Fingerprint(hashlib.sha256(held.reveal().encode()).hexdigest())
    assert str(held.fingerprint) == f"sha256:{held.fingerprint.sha256}"


def test_two_values_have_two_fingerprints(held, other_held):
    assert held.fingerprint != other_held.fingerprint


@pytest.mark.parametrize("sha256", ["", "abc", "A" * 64, "g" * 64, None])
def test_a_fingerprint_is_a_sha256_in_lowercase_hex(sha256):
    with pytest.raises(ValueError, match="SHA-256"):
        Fingerprint(sha256)


@pytest.mark.parametrize("text", ["", " ", " padded", "padded\n", None, b"bytes"])
def test_a_value_is_text_with_nothing_around_it(text):
    with pytest.raises(ValueError, match="secret's value"):
        SecretValue(text)


def test_values_with_the_same_text_are_equal(held):
    same = SecretValue(held.reveal())
    assert same == held
    assert hash(same) == hash(held)


def test_values_with_other_text_are_not_equal(held, other_held):
    assert held != other_held


def test_scrub_leaves_text_with_no_held_value_unchanged(held):
    text = "the inbox is empty; nothing was handled"
    assert scrub(text, [held]) == text


def test_scrub_forgets_values_from_earlier_calls_and_from_making_them():
    SecretValue("empty")
    assert scrub("the inbox is empty", [SecretValue("handled")]) == "the inbox is empty"
    assert scrub("the inbox is empty", []) == "the inbox is empty"


def test_scrub_marks_where_a_value_was(held):
    assert scrub(f"token {held.reveal()} refused", [held]) == f"token {SCRUBBED} refused"


def test_scrub_takes_only_secrets_values(held):
    with pytest.raises(TypeError, match="secrets' values"):
        scrub("text", [held.reveal()])


def test_scrub_never_looks_inside_its_own_mark():
    held = [SecretValue("made-up-and-long"), SecretValue("scrub")]
    assert scrub("x made-up-and-long y", held) == f"x {SCRUBBED} y"


def test_scrub_takes_a_value_given_twice(held):
    assert scrub(held.reveal(), [held, SecretValue(held.reveal())]) == SCRUBBED


def test_text_that_isnt_valid_unicode_has_a_fingerprint_and_compares():
    value = SecretValue("made-up\ud800value")
    assert value.fingerprint
    assert value == SecretValue("made-up\ud800value")
    assert value != SecretValue("made-up\ud801value")
