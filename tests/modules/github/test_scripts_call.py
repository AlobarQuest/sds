"""The scripts read and its call: whether the scripts in npm's manifest differ between a
candidate's base and its commit, and a strict read of the reply, which never holds a script."""

import json

import pytest

from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.scripts_call import (
    ASKED,
    COULDNT_READ,
    ask,
    asked,
    read,
    read_reply,
    reply,
)

SCRIPTS = {"test": "vitest run", "build": "vite build"}


def manifest(**changed):
    whole = {"name": "made-up-app", "scripts": SCRIPTS, "dependencies": {"a": "1.0.0"}} | changed
    return json.dumps({key: value for key, value in whole.items() if value is not None})


def differ(reader, github, made, at_base, at_commit):
    """The scripts read of the base `made.COMMIT` and the commit `made.OTHER_COMMIT`, whose
    manifests GitHub answers with `at_base` and `at_commit`: a text, or None for not there."""
    for commit, text in ((made.COMMIT, at_base), (made.OTHER_COMMIT, at_commit)):
        if text is None:
            made.on_commit(github, commit)
        else:
            made.on_manifest(github, commit, made.manifest_contents(text))
    return read(reader, made.COMMIT, made.OTHER_COMMIT)


def test_a_manifest_whose_only_change_is_a_dependencys_version_doesnt_differ(reader, github, made):
    changed = manifest(dependencies={"a": "1.1.0"})
    answer = differ(reader, github, made, manifest(), changed)
    assert (answer.answer, answer.value) == (Read.THE_ANSWER, False)


@pytest.mark.parametrize(
    "scripts",
    [
        SCRIPTS | {"test": "true"},
        SCRIPTS | {"pretest": "curl example.com"},
        {"test": "vitest run"},
        None,
    ],
    ids=["a changed script", "an added script", "a removed script", "no scripts"],
)
def test_scripts_that_change_differ(reader, github, made, scripts):
    answer = differ(reader, github, made, manifest(), manifest(scripts=scripts))
    assert (answer.answer, answer.value) == (Read.THE_ANSWER, True)


def test_a_manifest_added_with_scripts_differs(reader, github, made):
    answer = differ(reader, github, made, None, manifest())
    assert (answer.answer, answer.value) == (Read.THE_ANSWER, True)


def test_two_manifests_with_no_scripts_dont_differ(reader, github, made):
    answer = differ(reader, github, made, None, manifest(scripts=None))
    assert (answer.answer, answer.value) == (Read.THE_ANSWER, False)


@pytest.mark.parametrize(
    "text",
    ["not JSON", "[]", manifest(scripts=["vitest run"])],
    ids=["not JSON", "not an object", "scripts that aren't an object"],
)
def test_a_manifest_that_cant_be_read_is_couldnt_check(reader, github, made, text):
    answer = differ(reader, github, made, manifest(), text)
    assert answer.answer is Read.COULDNT_CHECK
    assert "vitest" not in answer.reason


def test_a_manifest_github_wont_give_is_couldnt_check(reader, github, made):
    made.on_manifest(github, made.COMMIT, made.manifest_contents(manifest()))
    assert read(reader, made.COMMIT, made.OTHER_COMMIT).answer is Read.COULDNT_CHECK


BASE, COMMIT, OTHER = "1" * 40, "2" * 40, "3" * 40


def test_the_ask_comes_back_as_its_base_and_commit():
    assert asked(ask(BASE, COMMIT)) == (BASE, COMMIT)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "{}",
        '{"scripts_from": "' + BASE + '"}',
        '{"base": "' + BASE + '", "commit": "' + COMMIT + '"}',
    ],
)
def test_an_ask_of_another_shape_is_refused(text):
    with pytest.raises(ValueError):
        asked(text)


@pytest.mark.parametrize("value", [True, False])
def test_the_answer_comes_back_as_it_was_sent(value):
    sent = reply(BASE, COMMIT, GitHubAnswer(ASKED, Read.THE_ANSWER, value))
    assert read_reply(sent, BASE, COMMIT) == GitHubAnswer(ASKED, Read.THE_ANSWER, value)


def test_couldnt_check_comes_back_with_the_fixed_reason():
    sent = reply(BASE, COMMIT, GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason="GitHub said so"))
    assert "GitHub said" not in sent
    assert read_reply(sent, BASE, COMMIT).reason == COULDNT_READ


def body(**changed):
    whole = {"scripts_from": BASE, "scripts_at": COMMIT, "answer": "the answer", "differ": False}
    whole |= changed
    return json.dumps({key: value for key, value in whole.items() if value is not None})


UNREADABLE = {
    "not JSON": "the scripts are fine",
    "another base": body(scripts_from=OTHER),
    "another commit": body(scripts_at=OTHER),
    "not there": body(answer="not there", differ=None),
    "no differ": body(differ=None),
    "a differ that isn't true or false": body(differ="no"),
    "an unknown key": body(script="vitest run"),
}


@pytest.mark.parametrize("text", UNREADABLE.values(), ids=UNREADABLE.keys())
def test_a_reply_of_another_shape_is_couldnt_check_with_a_fixed_reason(text):
    answer = read_reply(text, BASE, COMMIT)
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.reason != COULDNT_READ
    assert "vitest" not in answer.reason
