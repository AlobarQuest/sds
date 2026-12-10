"""A branch on an exception's text is failed, unless a dated marker excuses it."""

from datetime import date
from textwrap import dedent

import pytest

from sds.checks.exception_text_check import check_exception_text
from sds.checks.result import Answer
from sds.checks.run_check import run_check

TODAY = date(2026, 12, 10)
FIX = "branches on an exception's text; give the exception a typed field and match on that"
GOOD = "# text-branch: a third party's error; expires 2027-03-10; approved by Devon 2026-12-10"


def write(tmp_path, source, path="src/sds/part.py"):
    (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / path).write_text(dedent(source))


def result(tmp_path, today=TODAY):
    return run_check("exception text", lambda: check_exception_text(tmp_path, today=today))


def handler(line):
    return f"def f():\n    try:\n        g()\n    except ValueError as e:\n        {line}\n"


@pytest.mark.parametrize(
    "line",
    [
        "return str(e) == 'x'",
        "return str(e) != 'x'",
        "return 'x' in str(e)",
        "return 'x' not in str(e)",
        "return str(e).startswith('x')",
        "return str(e).lower().endswith('x')",
        "return e.args[0] == 'x'",
        "return 'x' in e.args[0]",
        "return e.message == 'x'",
        "return re.match('x', str(e))",
        "return re.search('x', e.args[0]) is None",
        "said = str(e)\n        return said.startswith('x')",
        "said = e.args[0]\n        return said == 'x'",
        "return [k for k in KINDS if k in str(e)]",
    ],
)
def test_a_branch_on_the_text_is_failed_and_names_its_fix(tmp_path, line):
    write(tmp_path, handler(line))
    found = result(tmp_path)
    assert found.answer is Answer.FAILED
    assert "src/sds/part.py:" in found.reason
    assert FIX in found.reason


def test_the_line_of_the_branch_is_named(tmp_path):
    write(tmp_path, handler("return str(e) == 'x'"))
    assert f"src/sds/part.py:5 {FIX}" in result(tmp_path).reason


@pytest.mark.parametrize(
    "line",
    [
        "raise Other(str(e)) from None",
        "log.warning(f'{e}')",
        "return Refused(reason=str(e))",
        "return ['bad: ' + str(e)]",
        "return e.kinds == ('a',)",
        "return type(e) is ValueError",
        "return len(e.args) != 1",
        "said = str(e)\n        return said",
        "return isinstance(e.args[0], str)",
    ],
)
def test_passing_the_text_along_is_passed(tmp_path, line):
    write(tmp_path, handler(line))
    assert result(tmp_path).answer is Answer.PASSED


def test_text_that_is_not_an_exceptions_is_passed(tmp_path):
    write(tmp_path, "def f(s):\n    return str(s) == 'x'\n")
    assert result(tmp_path).answer is Answer.PASSED


def test_the_name_is_only_the_handlers_own(tmp_path):
    write(
        tmp_path,
        "def f(e):\n    try:\n        g()\n    except ValueError as e:\n        pass\n"
        "    return str(e) == 'x'\n",
    )
    assert result(tmp_path).answer is Answer.PASSED


def test_a_parameter_typed_as_an_error_is_an_exception(tmp_path):
    write(tmp_path, "def f(refused: SecretError):\n    return 'a' in str(refused)\n")
    assert result(tmp_path).answer is Answer.FAILED


def test_tests_are_read_too(tmp_path):
    write(tmp_path, handler("return str(e) == 'x'"), "tests/part/test_part.py")
    assert result(tmp_path).answer is Answer.FAILED


def marked(comment, *, above=False):
    code = "return str(e) == 'x'"
    return handler(f"{comment}\n        {code}" if above else f"{code}  {comment}")


@pytest.mark.parametrize("above", [False, True])
def test_a_valid_marker_excuses_the_line(tmp_path, above):
    write(tmp_path, marked(GOOD, above=above))
    assert result(tmp_path).answer is Answer.PASSED


def test_a_marker_on_another_line_excuses_nothing(tmp_path):
    write(tmp_path, handler(f"{GOOD}\n        pass\n        return str(e) == 'x'"))
    assert result(tmp_path).answer is Answer.FAILED


def test_the_expiry_day_itself_still_excuses(tmp_path):
    write(tmp_path, marked(GOOD))
    assert result(tmp_path, today=date(2027, 3, 10)).answer is Answer.PASSED


def test_an_expired_marker_is_failed(tmp_path):
    write(tmp_path, marked(GOOD))
    found = result(tmp_path, today=date(2027, 3, 11))
    assert found.answer is Answer.FAILED
    assert "src/sds/part.py:5 its exception expired on 2027-03-10" in found.reason


@pytest.mark.parametrize(
    ("comment", "problem"),
    [
        ("# text-branch: ; expires 2027-03-10; approved by Devon 2026-12-10", "gives no reason"),
        ("# text-branch:", "gives no reason"),
        ("# text-branch: why", "has no expiry date"),
        ("# text-branch: why; expires soon; approved by Devon 2026-12-10", "has no expiry date"),
        (
            "# text-branch: why; expires 2027-13-40; approved by Devon 2026-12-10",
            "has no expiry date",
        ),
        ("# text-branch: why; expires 2027-03-10", "isn't approved"),
        ("# text-branch: why; expires 2027-03-10; approved by", "isn't approved"),
    ],
)
def test_a_marker_without_its_parts_is_failed_and_says_which(tmp_path, comment, problem):
    write(tmp_path, marked(comment))
    found = result(tmp_path)
    assert found.answer is Answer.FAILED
    assert f"src/sds/part.py:5 its exception {problem}" in found.reason


def test_a_marker_on_a_line_with_no_branch_is_failed(tmp_path):
    write(tmp_path, f"x = 1  {GOOD}\n")
    assert "excuses nothing" in result(tmp_path).reason


def test_a_marker_in_a_string_is_not_a_marker(tmp_path):
    write(tmp_path, handler(f"return str(e) == {GOOD!r}"))
    assert result(tmp_path).answer is Answer.FAILED


def test_a_file_that_is_not_python_is_ignored(tmp_path):
    write(tmp_path, "str(e) == 'x'", "notes.txt")
    write(tmp_path, "x = 1\n")
    assert result(tmp_path).answer is Answer.PASSED


def test_no_python_files_is_couldnt_check(tmp_path):
    assert result(tmp_path).answer is Answer.COULDNT_CHECK


def test_a_file_that_does_not_parse_is_couldnt_check(tmp_path):
    write(tmp_path, "def (:\n")
    assert result(tmp_path).answer is Answer.COULDNT_CHECK


@pytest.mark.parametrize(
    "line",
    [
        "return PATTERN.search(str(e))",
        "return PATTERN.match(e.args[0])",
        "return PATTERN.fullmatch(str(e))",
        "return PATTERN.findall(str(e))",
        "return PATTERN.finditer(str(e))",
        "return PATTERN.sub('', str(e))",
        "return PATTERN.split(str(e))",
        "return re.sub('a', 'b', string=str(e))",
        "return str(e)[:5] == 'x'",
        "return str(e).split(':')[0] == 'x'",
        "return repr(e) == 'x'",
        "return e.args == ('x',)",
        "return 'x' in e.args",
        "return e.args[0] == 'x'",
        "return e.args[0] == b'x'",
        "match str(e):\n            case 'x':\n                return 1",
        "match e.args[0]:\n            case 'x':\n                return 1",
        "said = str(e)\n        match said:\n            case 'x':\n                return 1",
    ],
)
def test_more_shapes_of_a_branch_on_the_text_are_failed(tmp_path, line):
    write(tmp_path, handler(line))
    assert FIX in result(tmp_path).reason


@pytest.mark.parametrize(
    "line",
    [
        "return e.args[0] == 2",
        "return e.args[0] != None",
        "return e.args[1] in (1, 2)",
        "match e:\n            case ValueError():\n                return 1",
        "return PATTERN.search(other)",
        "return str(e) is None",
    ],
)
def test_comparing_to_something_that_is_not_text_is_passed(tmp_path, line):
    write(tmp_path, handler(line))
    assert result(tmp_path).answer is Answer.PASSED


NESTED = """
def f():
    try:
        g()
    except ValueError as e:
{body}
"""


@pytest.mark.parametrize(
    "body",
    [
        "        def matches(e: str):\n            return str(e) == 'x'",
        "        def matches(e):\n            return str(e) == 'x'",
        "        def matches(*, e):\n            return str(e) == 'x'",
        "        def matches(*e):\n            return str(e) == 'x'",
        "        matches = lambda e: str(e) == 'x'",
        "        def matches():\n            e = 'a'\n            return str(e) == 'x'",
        "        class A:\n            e = 'a'\n            ok = str(e) == 'x'",
        "        ok = [e for e in items if str(e) == 'x']",
        "        ok = {e: 1 for e in items if str(e) == 'x'}",
        "        def matches(e: str):\n            said = str(e)\n            return said == 'x'",
    ],
)
def test_a_nested_scope_that_rebinds_the_name_does_not_inherit_it(tmp_path, body):
    write(tmp_path, NESTED.format(body=body))
    assert result(tmp_path).answer is Answer.PASSED


@pytest.mark.parametrize(
    "body",
    [
        "        def matches():\n            return str(e) == 'x'",
        "        matches = lambda: str(e) == 'x'",
        "        ok = [x for x in items if str(e) == x]",
        "        said = str(e)\n        def matches():\n            return said == 'x'",
        "        def matches(other):\n            return str(e) == other",
    ],
)
def test_a_nested_scope_that_uses_the_outer_name_is_flagged(tmp_path, body):
    write(tmp_path, NESTED.format(body=body))
    assert FIX in result(tmp_path).reason


def test_an_alias_in_a_nested_scope_is_followed_there(tmp_path):
    body = (
        "        def matches(e: ValueError):\n"
        "            said = str(e)\n"
        "            return said == 'x'"
    )
    write(tmp_path, NESTED.format(body=body))
    assert FIX in result(tmp_path).reason


def test_the_marker_must_come_with_a_date_for_its_approval(tmp_path):
    write(tmp_path, marked("# text-branch: why; expires 2027-03-10; approved by Devon"))
    assert "its exception has no approval date" in result(tmp_path).reason


def test_a_marker_expiring_more_than_90_days_after_its_approval_is_failed(tmp_path):
    write(tmp_path, marked("# text-branch: why; expires 2027-03-11; approved by Devon 2026-12-10"))
    assert "its exception expires more than 90 days after its approval" in result(tmp_path).reason


def test_a_marker_expiring_90_days_after_its_approval_is_passed(tmp_path):
    write(tmp_path, marked(GOOD))
    assert result(tmp_path).answer is Answer.PASSED


@pytest.mark.parametrize(
    "comment",
    [
        "# text-branch: a; b; expires 2027-03-10; approved by Devon 2026-12-10",
        "# see text-branch: why; expires 2027-03-10; approved by Devon 2026-12-10",
    ],
)
def test_a_comment_that_names_a_marker_and_doesnt_parse_is_reported(tmp_path, comment):
    write(tmp_path, f"x = 1  {comment}\n")
    found = result(tmp_path)
    assert found.answer is Answer.FAILED
    assert "src/sds/part.py:1 its exception is malformed" in found.reason


def test_a_form_feed_does_not_move_the_marker_line(tmp_path):
    marker = f"        {GOOD}\n"
    code = handler("return str(e) == 'x'").replace("        return", marker + "        return")
    write(tmp_path, "x = 1\x0c\n" + code)
    assert result(tmp_path).answer is Answer.PASSED
