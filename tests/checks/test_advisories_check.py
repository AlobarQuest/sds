"""The check against known vulnerabilities, on a made-up lock and a made-up OSV: its three answers,
and that a reply of another shape is never read as "nothing known"."""

import json
import re
from pathlib import Path

import pytest

from sds.checks import advisories_check
from sds.checks.advisories_check import ABOUT, check_advisories, main
from sds.checks.pins_check import ENTRIES_KEY, LOCK_FILE
from sds.checks.result import Answer
from sds.checks.run_check import run_check
from sds.identity_and_secrets.outbound import Outbound, Reply

WORKFLOW = Path(__file__).parents[2] / ".github" / "workflows" / "advisories.yml"
PYPI = 'registry = "https://pypi.org/simple"'
NONE_KNOWN = {"results": [{}, {}]}
ONE_KNOWN = {"results": [{}, {"vulns": [{"id": "GHSA-made-up", "modified": "x"}]}]}


def lock(source=PYPI):
    entries = [
        ("demo", "0.1.0", 'editable = "."'),
        ("first-one", "1.0", PYPI),
        ("Second.One", "2.0", source),
    ]
    return "version = 1\n" + "".join(
        f'[[{ENTRIES_KEY}]]\nname = "{name}"\nversion = "{version}"\nsource = {{ {given} }}\n'
        for name, version, given in entries
    )


def advisory(*fixed, name="second-one", kind="ECOSYSTEM"):
    events = [{"introduced": "0"}, *({"fixed": each} for each in fixed)]
    return {
        "affected": [
            {
                ABOUT: {"name": name, "ecosystem": "PyPI"},
                "ranges": [{"type": kind, "events": events}],
            }
        ]
    }


class Osv:
    """A made-up OSV: what it answers an ask, and an advisory's page, each a body, a `Reply`, or an
    error to raise."""

    def __init__(self, asked, page=None):
        self.answers = {"POST": asked, "GET": page}
        self.sent = []

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        self.sent.append((method, url, body))
        answer = self.answers[method]
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, Reply) else Reply(200, json.dumps(answer).encode())


@pytest.fixture
def check(tmp_path):
    def run(osv, text=None):
        (tmp_path / LOCK_FILE).write_text(text or lock())
        outbound = Outbound(osv, sleep=lambda _: None)
        return run_check("made up", lambda: check_advisories(tmp_path, outbound))

    return run


def test_no_known_vulnerability_passes_and_asks_about_every_locked_version(check):
    osv = Osv(NONE_KNOWN)

    checked = check(osv)

    assert checked.answer is Answer.PASSED, checked
    assert checked.examined == "2 locked dependencies"
    [(method, url, body)] = osv.sent
    assert (method, url) == ("POST", "https://api.osv.dev/v1/querybatch")
    assert json.loads(body)["queries"] == [
        {ABOUT: {"name": "first-one", "ecosystem": "PyPI"}, "version": "1.0"},
        {ABOUT: {"name": "second-one", "ecosystem": "PyPI"}, "version": "2.0"},
    ]


@pytest.mark.parametrize(
    ("page", "said"),
    [
        (advisory("2.1"), "fixed in 2.1"),
        (advisory("2.1", "3.4"), "fixed in 2.1 or 3.4"),
        (advisory("9.9", name="another"), "which gives no fixed version"),
        (advisory("abc123", kind="GIT"), "which gives no fixed version"),
        (advisory(), "which gives no fixed version"),
    ],
)
def test_a_known_vulnerability_fails_naming_the_dependency_advisory_and_fix(check, page, said):
    checked = check(Osv(ONE_KNOWN, page))

    assert checked.answer is Answer.FAILED, checked
    assert checked.reason == f"second-one 2.0: GHSA-made-up, {said}"


@pytest.mark.parametrize("page", [TimeoutError(), Reply(404, b"{}"), advisory("::error::x")])
def test_an_advisory_whose_fix_cant_be_read_still_fails(check, page):
    checked = check(Osv(ONE_KNOWN, page))

    assert checked.answer is Answer.FAILED, checked
    assert "GHSA-made-up, whose fixed version couldn't be read" in checked.reason
    assert "::error::" not in checked.reason


@pytest.mark.parametrize(
    "asked",
    [
        TimeoutError(),
        Reply(500, b""),
        Reply(302, b""),
        Reply(200, b"not json"),
        {},
        {"results": []},
        {"results": [{}]},
        {"results": [{}, None]},
        {"results": [{}, {"error": "x"}]},
        {"results": [{}, {"vulns": [{}]}]},
        {"results": [{}, {"vulns": [{"id": "../x\n::error::y"}]}]},
        {"results": [{}, {"next_page_token": "more"}]},
    ],
)
def test_no_answer_or_one_of_another_shape_is_couldnt_check(check, asked):
    checked = check(Osv(asked))

    assert checked.answer is Answer.COULDNT_CHECK, checked


@pytest.mark.parametrize(
    "source", ['git = "https://example.test/x"', 'registry = "https://pypi.example/simple"']
)
def test_a_dependency_from_elsewhere_is_couldnt_check(check, source):
    checked = check(Osv({"results": [{}]}), lock(source))

    assert checked.answer is Answer.COULDNT_CHECK, checked
    assert checked.reason == "Second.One 2.0 isn't from PyPI"


def test_a_lock_with_nothing_in_it_is_couldnt_check(check):
    checked = check(Osv({"results": []}), f"version = 1\n{ENTRIES_KEY} = []\n")

    assert checked.answer is Answer.COULDNT_CHECK, checked


@pytest.mark.parametrize(
    ("asked", "code", "said"),
    [
        (NONE_KNOWN, 0, "known vulnerabilities: passed"),
        (ONE_KNOWN, 1, "known vulnerabilities: failed"),
        (TimeoutError(), 3, "known vulnerabilities: couldn't check"),
    ],
)
def test_the_command_exits_0_for_passed_alone(tmp_path, monkeypatch, capsys, asked, code, said):
    (tmp_path / LOCK_FILE).write_text(lock())
    monkeypatch.chdir(tmp_path)

    assert main(Outbound(Osv(asked, advisory("2.1")), sleep=lambda _: None)) == code
    assert capsys.readouterr().out.startswith(said)


def test_the_workflow_runs_it_weekly_and_on_each_pull_request_and_can_only_read():
    text = WORKFLOW.read_text()

    assert re.search(
        r'^on:\n  pull_request:\n  schedule:\n    - cron: "\d+ \d+ \* \* \d"$', text, re.M
    )
    assert re.findall(r"permissions:\n((?:  .+\n)+)", text) == ["  contents: read\n"]
    assert f"run: .venv/bin/python -I -m {advisories_check.__name__}\n" in text
    assert "continue-on-error" not in text and "secrets." not in text
