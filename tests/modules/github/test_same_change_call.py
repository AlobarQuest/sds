"""The same-change comparison as a call: the ask and the reply both ways, a strict read of the
reply, and the module's answering side, built here from two line-by-line reads and each round's
file modes at its candidate commit."""

import json
import secrets

import pytest

from sds.modules.github.answers import Read
from sds.modules.github.same_change import COPIED, Compared, Round, SameChange, compare
from sds.modules.github.same_change_call import (
    COULDNT_READ,
    Rounds,
    ask,
    asked,
    read_reply,
    reply,
)

ACCEPTED_BASE = "a" * 40
ACCEPTED_COMMIT = "b" * 40
REBUILT_BASE = "c" * 40
REBUILT_COMMIT = "d" * 40
OTHER = "e" * 40
COMMITS = (ACCEPTED_BASE, ACCEPTED_COMMIT, REBUILT_BASE, REBUILT_COMMIT)
ROUNDS = Rounds(*COMMITS)
COMMIT_KEYS = ("accepted_base", "accepted_commit", "rebuilt_base", "rebuilt_commit")
# A path and a patch line no reply or reason would hold by chance, so finding one shows a leak.
DISTINCTIVE = "src/zz-distinctive-made-up-path.py"
DISTINCTIVE_LINE = "+zz_distinctive_made_up_line = 1"


def body(**changed):
    """A reply's object of the same, with `changed` keys replaced; None leaves a key out."""
    whole = dict(zip(COMMIT_KEYS, COMMITS, strict=True)) | {"answer": Compared.THE_SAME.value}
    whole |= changed
    return json.dumps({key: value for key, value in whole.items() if value is not None})


def made_up_rounds():
    return Rounds(*(secrets.token_hex(20) for _ in COMMIT_KEYS))


def test_the_ask_comes_back_as_its_four_commits():
    rounds = made_up_rounds()
    assert asked(ask(rounds)) == rounds


def test_the_ask_names_each_round_by_its_own_key():
    assert json.loads(ask(ROUNDS)) == dict(zip(COMMIT_KEYS, COMMITS, strict=True))


@pytest.mark.parametrize("at", range(4))
def test_rounds_name_only_commits(at):
    commits = list(COMMITS)
    commits[at] = DISTINCTIVE
    with pytest.raises(ValueError) as refused:
        Rounds(*commits)
    assert DISTINCTIVE not in str(refused.value)


def test_two_rounds_of_the_same_base_and_commit_are_refused():
    with pytest.raises(ValueError):
        Rounds(ACCEPTED_BASE, ACCEPTED_COMMIT, ACCEPTED_BASE, ACCEPTED_COMMIT)


def test_two_rounds_that_share_only_a_base_or_a_commit_are_rounds():
    Rounds(ACCEPTED_BASE, ACCEPTED_COMMIT, ACCEPTED_BASE, REBUILT_COMMIT)
    Rounds(ACCEPTED_BASE, ACCEPTED_COMMIT, REBUILT_BASE, ACCEPTED_COMMIT)


def an_ask(**changed):
    whole = dict(zip(COMMIT_KEYS, COMMITS, strict=True)) | changed
    return json.dumps({key: value for key, value in whole.items() if value is not None})


BAD_ASKS = {
    "not JSON": "not JSON",
    "a list": json.dumps(list(COMMITS)),
    "an extra key": an_ask(more="x"),
    "an answer in it": an_ask(answer=Compared.THE_SAME.value),
    "no rebuilt commit": an_ask(rebuilt_commit=None),
    "a commit that isn't a commit": an_ask(rebuilt_commit=DISTINCTIVE),
    "a commit that isn't text": an_ask(accepted_base=7),
    "equal pairs": an_ask(rebuilt_base=ACCEPTED_BASE, rebuilt_commit=ACCEPTED_COMMIT),
    "a duplicate key": an_ask().replace(
        '"rebuilt_base"', f'"accepted_base": "{OTHER}", "rebuilt_base"'
    ),
}


@pytest.mark.parametrize("text", BAD_ASKS.values(), ids=BAD_ASKS.keys())
def test_an_ask_of_another_shape_is_refused_without_repeating_it(text):
    with pytest.raises(ValueError) as refused:
        asked(text)
    assert DISTINCTIVE not in str(refused.value)


@pytest.mark.parametrize("answer", [Compared.THE_SAME, Compared.DIFFERENT])
def test_the_same_and_different_come_back_as_they_were_written(answer):
    assert read_reply(reply(ROUNDS, SameChange(answer)), ROUNDS) == SameChange(answer)


def test_couldnt_check_comes_back_as_couldnt_check_without_its_reason():
    text = reply(ROUNDS, SameChange(Compared.COULDNT_CHECK, COPIED))
    assert set(json.loads(text)) == {*COMMIT_KEYS, "answer"}
    assert COPIED not in text
    assert read_reply(text, ROUNDS) == SameChange(Compared.COULDNT_CHECK, COULDNT_READ)


def test_the_same_answer_gives_the_same_text():
    assert reply(ROUNDS, SameChange(Compared.DIFFERENT)) == reply(
        ROUNDS, SameChange(Compared.DIFFERENT)
    )


MALFORMED = {
    "not JSON": "not JSON",
    "a list": json.dumps(list(COMMITS)),
    "text": json.dumps(Compared.THE_SAME.value),
    "an unknown key": body(more="x"),
    "a path": body(paths=[DISTINCTIVE]),
    "a line": body(lines=[DISTINCTIVE_LINE]),
    "a reason": body(answer=Compared.COULDNT_CHECK.value, reason="GitHub said so"),
    "no answer": body(answer=None),
    "an unknown answer": body(answer="fine"),
    "a read's answer": body(answer="the answer"),
    "a capitalized answer": body(answer="The same"),
    "an answer with a trailing space": body(answer="the same "),
    "an answer that isn't text": body(answer=True),
    "a constant": body().replace('"answer": "the same"', '"answer": NaN'),
    "a duplicate key": body().replace('"answer"', f'"accepted_base": "{ACCEPTED_BASE}", "answer"'),
    "a commit that isn't a commit": body(rebuilt_commit=REBUILT_COMMIT[:39]),
    "a commit that isn't text": body(accepted_commit=7),
    "deep nesting": '{"accepted_base": ' + "[" * 100_000 + "]" * 100_000 + "}",
    "not text at all": b"{}",
}


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_a_reply_of_any_other_shape_is_couldnt_check(text):
    read = read_reply(text, ROUNDS)
    assert read.answer is Compared.COULDNT_CHECK
    assert read.reason.strip()
    assert read.reason != COULDNT_READ


@pytest.mark.parametrize("key", COMMIT_KEYS)
def test_a_reply_naming_another_commit_is_couldnt_check(key):
    read = read_reply(body(**{key: OTHER}), ROUNDS)
    assert read.answer is Compared.COULDNT_CHECK


def test_a_reply_for_the_rounds_the_other_way_round_is_couldnt_check():
    swapped = Rounds(REBUILT_BASE, REBUILT_COMMIT, ACCEPTED_BASE, ACCEPTED_COMMIT)
    assert read_reply(reply(swapped, SameChange(Compared.THE_SAME)), ROUNDS).answer is (
        Compared.COULDNT_CHECK
    )


def test_each_kind_of_refusal_says_why_in_its_own_words():
    def reason(name):
        return read_reply(MALFORMED[name], ROUNDS).reason

    kinds = [
        "not JSON",
        "an unknown key",
        "an unknown answer",
        "a commit that isn't a commit",
    ]
    other_commit = read_reply(body(rebuilt_commit=OTHER), ROUNDS).reason
    reasons = {reason(name) for name in kinds} | {other_commit}
    assert len(reasons) == len(kinds) + 1
    assert reason("a list") == reason("not JSON")


def test_no_reason_repeats_the_reply():
    for text in (body(paths=[DISTINCTIVE]), body(answer=DISTINCTIVE_LINE)):
        reason = read_reply(text, ROUNDS).reason
        assert DISTINCTIVE not in reason
        assert DISTINCTIVE_LINE not in reason


# The module's answering side, which `src` doesn't hold: the ask's two rounds read through the
# reader's `lines_changed` from the fake GitHub, then each round's modes at its candidate commit for
# every file either round changed, compared, and replied.


def answering(reader, text):
    rounds = asked(text)
    accepted = reader.lines_changed(rounds.accepted_base, rounds.accepted_commit)
    rebuilt = reader.lines_changed(rounds.rebuilt_base, rounds.rebuilt_commit)
    paths = {
        change.path
        for read in (accepted, rebuilt)
        if read.answer is Read.THE_ANSWER
        for change in read.value
    }
    accepted_modes = reader.file_modes(rounds.accepted_commit, paths)
    rebuilt_modes = reader.file_modes(rounds.rebuilt_commit, paths)
    return reply(rounds, compare(Round(accepted, accepted_modes), Round(rebuilt, rebuilt_modes)))


ONE_HUNK = f"@@ -1,2 +1,2 @@\n kept = 1\n-gone = 2\n{DISTINCTIVE_LINE}"
MOVED_HUNK = f"@@ -1,2 +1,2 @@\n other = 1\n-gone = 2\n{DISTINCTIVE_LINE}"


@pytest.fixture
def on_round(github, made):
    """Answers the comparison of `base`...`commit` with `files`, the commit ahead of its base, and
    the modes at `commit` with DISTINCTIVE's `mode`."""

    def answer(base, commit, files, mode="100644"):
        github.on(
            f"{made.REPO}/compare/{base}...{commit}",
            made.comparison("ahead", base, files, [{"sha": commit}]),
            page=1,
            per_page=1,
        )
        tree = commit[:39] + "f"
        made.on_modes(github, commit, tree, made.entry(DISTINCTIVE, mode))

    return answer


def lines_of(made, patch):
    return [made.file(DISTINCTIVE, "modified", patch=patch)]


@pytest.mark.parametrize(
    ("accepted", "rebuilt", "expected"),
    [
        (ONE_HUNK, ONE_HUNK, SameChange(Compared.THE_SAME)),
        (ONE_HUNK, MOVED_HUNK, SameChange(Compared.DIFFERENT)),
        (ONE_HUNK, None, SameChange(Compared.COULDNT_CHECK, COULDNT_READ)),
    ],
    ids=["the same", "different", "couldn't check"],
)
def test_the_module_answers_from_two_line_by_line_reads(
    reader, on_round, made, accepted, rebuilt, expected
):
    on_round(ACCEPTED_BASE, ACCEPTED_COMMIT, lines_of(made, accepted))
    if rebuilt is not None:
        on_round(REBUILT_BASE, REBUILT_COMMIT, lines_of(made, rebuilt))
    text = answering(reader, ask(ROUNDS))
    assert DISTINCTIVE not in text
    assert DISTINCTIVE_LINE not in text
    read = read_reply(text, ROUNDS)
    assert read == expected
    assert DISTINCTIVE not in read.reason


def test_the_module_answers_different_when_only_a_files_mode_differs(reader, on_round, made):
    on_round(ACCEPTED_BASE, ACCEPTED_COMMIT, lines_of(made, ONE_HUNK), mode="100644")
    on_round(REBUILT_BASE, REBUILT_COMMIT, lines_of(made, ONE_HUNK), mode="100755")
    text = answering(reader, ask(ROUNDS))
    assert DISTINCTIVE not in text
    assert "100755" not in text
    assert read_reply(text, ROUNDS) == SameChange(Compared.DIFFERENT)


def test_the_module_answers_couldnt_check_when_a_rounds_modes_arent_read(
    reader, on_round, github, made
):
    on_round(ACCEPTED_BASE, ACCEPTED_COMMIT, lines_of(made, ONE_HUNK))
    on_round(REBUILT_BASE, REBUILT_COMMIT, lines_of(made, MOVED_HUNK))
    tree = REBUILT_COMMIT[:39] + "f"
    github.on(f"{made.REPO}/git/trees/{tree}", made.tree(tree, truncated=True), recursive=1)
    read = read_reply(answering(reader, ask(ROUNDS)), ROUNDS)
    assert read == SameChange(Compared.COULDNT_CHECK, COULDNT_READ)
