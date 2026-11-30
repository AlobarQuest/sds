import pytest

from sds.checks.result import Answer, Result, combine

PASSED = Result("a", Answer.PASSED)
FAILED = Result("b", Answer.FAILED, "it's broken")
COULDNT = Result("c", Answer.COULDNT_CHECK, "no tool")


def test_there_are_three_answers():
    assert [answer.value for answer in Answer] == ["passed", "failed", "couldn't check"]


@pytest.mark.parametrize("result", [PASSED, FAILED, COULDNT])
def test_a_result_cannot_be_read_as_true_or_false(result):
    for value in (result, result.answer):
        with pytest.raises(TypeError):
            bool(value)
    with pytest.raises(TypeError):
        all([result])


@pytest.mark.parametrize("answer", [Answer.FAILED, Answer.COULDNT_CHECK])
def test_an_answer_that_is_not_passed_needs_a_reason(answer):
    with pytest.raises(ValueError):
        Result("a", answer, " ")


def test_passed_has_no_reason():
    with pytest.raises(ValueError):
        Result("a", Answer.PASSED, "a reason")


def test_a_result_needs_its_checks_name():
    with pytest.raises(ValueError):
        Result(" ", Answer.PASSED)


@pytest.mark.parametrize("answer", [True, "passed", None])
def test_nothing_but_an_answer_is_an_answer(answer):
    with pytest.raises(TypeError):
        Result("a", answer)


@pytest.mark.parametrize(
    ("results", "answer"),
    [
        ([PASSED, PASSED], Answer.PASSED),
        ([PASSED, COULDNT], Answer.COULDNT_CHECK),
        ([COULDNT, FAILED, PASSED], Answer.FAILED),
        ([], Answer.COULDNT_CHECK),
    ],
)
def test_combine(results, answer):
    assert combine("all", results).answer is answer


def test_a_combined_result_names_the_checks_behind_it():
    assert combine("all", [PASSED, FAILED, COULDNT, FAILED]).reason == "b, b"
