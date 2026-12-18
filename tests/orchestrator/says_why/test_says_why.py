"""The reasons an error says in SDS's own words, found on it or on what caused it."""

from sds.orchestrator.says_why import SaysWhyError, why_raised


def test_the_reasons_are_found_on_what_caused_the_error():
    try:
        try:
            raise SaysWhyError("zz-text", ("a check isn't completed",))
        except SaysWhyError as cause:
            raise RuntimeError("wrapped") from cause
    except RuntimeError as error:
        assert why_raised(error) == ("a check isn't completed",)


def test_an_error_that_says_no_reason_gives_none():
    assert why_raised(RuntimeError("zz-text")) == ()


def test_a_chain_of_causes_that_loops_gives_none_and_ends():
    first, second = RuntimeError("one"), RuntimeError("two")
    first.__cause__, second.__cause__ = second, first
    assert why_raised(first) == ()
