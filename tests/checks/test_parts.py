"""Which part runs each test: every test in one part, the parts about even in time."""

import json

import pytest

from sds.checks.parts import SECONDS_FILE, Part, read_seconds, share_of, summed_up

TESTS = [f"tests/a/test_{file}.py::test_{n}" for file in "abcdef" for n in range(7)]


def cut(total, tests, measured):
    return [share_of(Part(number, total), tests, measured) for number in range(1, total + 1)]


@pytest.mark.parametrize("total", [1, 2, 4, 50])
@pytest.mark.parametrize("measured", [{}, {"tests/a/test_b.py": 90.0, TESTS[30]: 40.0}])
def test_every_test_is_in_one_part(total, measured):
    parts = cut(total, TESTS, measured)
    assert sorted(test for part in parts for test in part) == sorted(TESTS)


@pytest.mark.parametrize("slow", [TESTS[0], TESTS[20], TESTS[-1]])
@pytest.mark.parametrize("total", [2, 16, len(TESTS)])
def test_no_part_is_empty_however_slow_one_test_is(total, slow):
    assert all(cut(total, TESTS, {slow: 1000.0}))


def test_the_order_tests_are_collected_in_changes_nothing():
    assert cut(3, TESTS[::-1], {}) == cut(3, TESTS, {})


def test_the_parts_are_even_in_time_and_not_in_tests():
    measured = {f"tests/a/test_{file}.py": 1.0 for file in "bcdef"} | {"tests/a/test_a.py": 5.0}
    first, second = cut(2, TESTS, measured)
    assert first == {test for test in TESTS if test.startswith("tests/a/test_a.py")}
    assert len(second) == 35


def test_a_test_nothing_has_measured_is_in_a_part():
    new = "tests/z/test_new.py::test_new"
    assert [new in part for part in cut(4, [*TESTS, new], {TESTS[0]: 1.0})].count(True) == 1


def test_a_slow_test_is_measured_apart_from_its_files_others():
    seconds = {"tests/a/test_a.py::test_x": 9.0, "tests/a/test_a.py::test_y": 0.5}
    seconds["tests/a/test_a.py::test_z[a::b]"] = 0.25
    assert summed_up(seconds) == {"tests/a/test_a.py": 0.75, "tests/a/test_a.py::test_x": 9.0}


def test_the_measured_seconds_can_be_read():
    assert read_seconds() == json.loads(SECONDS_FILE.read_text())
    assert all(taken >= 0 for taken in read_seconds().values())


@pytest.mark.parametrize("text", ["0/2", "3/2", "2", "1/0", "a/b", "1/2/3", ""])
def test_a_part_that_isnt_one_is_refused(text):
    with pytest.raises(ValueError):
        Part.named(text)
