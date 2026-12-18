"""Rule 30 at Propose: a model's draft is checked before it's used.

Every reason a draft is refused is reached here, and none repeats what it refused: each bad draft
holds `WORDS`, in a key, a case, a kind, an item, or a part's text.
"""

import json

import pytest

from sds.propose import draft
from sds.propose.draft import Refusal, Refused, read_draft
from sds.propose.proposal_version import CONTENT_BYTES
from sds.propose.what_it_may_touch import ItemKind
from tests.propose.draft.conftest import CLIENT, MEMBER, WORDS, flag, items, parts, read, reply

FILE = "a file path in the member"

REACHES = {
    Refusal.NOT_A_DRAFT: [
        WORDS,
        "",
        f'"{WORDS}"',
        f'["{WORDS}"]',
        "7",
        "null",
        reply()[:-1],
        reply() + f" {WORDS}",
        reply(restatement=WORDS)[:-1] + ',"restatement":"again"}',
        reply(restatement=float("nan")),
        reply(restatement=float("inf")),
        reply(restatement=float("-inf")),
        "[" * 100_000 + "]" * 100_000,
        '{"restatement": "' + WORDS + ' \ud800"}',
        b'{"restatement": "words-of-a-refused-draft"}',
        None,
        "1" * 5_000,
    ],
    Refusal.OVER_ITS_BYTES: [
        reply(restatement=WORDS * (CONTENT_BYTES // len(WORDS))),
        # Fewer characters than the bytes allowed, and more bytes.
        '{"restatement": "' + "é" * (CONTENT_BYTES // 2 + 1) + '"}',
    ],
    Refusal.PART_MISSING: [
        *(json.dumps({k: v for k, v in parts().items() if k != gone}) for gone in parts()),
        "{}",
    ],
    Refusal.PART_NOT_ITS_OWN: [
        reply(**{WORDS: "a part a model made up"}),
        reply(client=CLIENT),
        reply(member=MEMBER),
        json.dumps({"comes_to_the_warden": "too big", WORDS: 1}),
        json.dumps(parts() | {"comes_to_the_warden": "too big"}),
    ],
    Refusal.WRONG_SHAPE: [
        *(reply(**{part: [WORDS]}) for part in ("restatement", "what_would_change")),
        reply(what_the_client_sees=7),
        reply(restatement=None),
        *(reply(**{part: WORDS}) for part in ("may_touch", "breaks_asked_for", "follow_ups")),
        reply(breaks_asked_for=[WORDS, 7]),
        reply(follow_ups=[[WORDS]]),
        reply(may_touch={FILE: WORDS}),
        reply(may_touch=[WORDS]),
        reply(may_touch=[[FILE]]),
        reply(may_touch=[[FILE, WORDS, WORDS]]),
        reply(may_touch=[[FILE, 7]]),
        reply(may_touch=[[None, WORDS]]),
        reply(may_touch=[[FILE, f"{WORDS}/"]]),
        reply(may_touch=[[FILE, "app/page.py"], [FILE, f"app/{WORDS}/"]]),
        reply(tasks=WORDS),
        reply(tasks=[WORDS, 7]),
    ],
    Refusal.UNKNOWN_KIND: [
        reply(may_touch=[[WORDS, "app/page.py"]]),
        reply(may_touch=[["FILE_PATH", "app/page.py"]]),
        reply(may_touch=[["a file path in the member ", "app/page.py"]]),
    ],
    Refusal.NOT_A_REQUESTS_KIND: [
        reply(may_touch=[[ItemKind.SECRET.value, WORDS]]),
        reply(may_touch=[[FILE, "app/page.py"], [ItemKind.APP.value, WORDS]]),
    ],
    Refusal.UNKNOWN_CASE: [
        flag(WORDS),
        flag("Too big"),
        flag("too big "),
        flag("TOO_BIG"),
        flag(""),
        flag(None),
        flag(["too big"]),
    ],
    Refusal.NOT_A_PROPOSAL: [
        reply(restatement=" "),
        reply(what_the_client_sees=""),
        reply(may_touch=[]),
        reply(may_touch=[[FILE, f"/{WORDS}"]]),
        reply(may_touch=[[FILE, f"{WORDS}/../x"]]),
        reply(may_touch=[[FILE, WORDS], [FILE, WORDS]]),
        reply(may_touch=[["a named setting", " "]]),
        reply(follow_ups=[WORDS, WORDS]),
        reply(breaks_asked_for=[""]),
        reply(restatement=f"{WORDS} \ud800"),
    ],
    Refusal.TASKS_NOT_A_BREAKDOWN: [
        reply(tasks=[]),
        reply(tasks=[" "]),
        reply(tasks=[WORDS, WORDS]),
        reply(tasks=[f"{WORDS} \ud800"]),
    ],
}


def _cases():
    for reason, texts in REACHES.items():
        for number, text in enumerate(texts):
            yield pytest.param(text, reason, id=f"{reason.name}-{number}")


def test_rule_30_every_reason_but_the_model_stations_is_reached_here():
    assert set(REACHES) == set(Refusal) - {Refusal.MODEL_COULDNT_CHECK}


@pytest.mark.parametrize(("text", "reason"), list(_cases()))
def test_rule_30_a_bad_draft_is_refused_by_its_reason_and_not_repeated(text, reason):
    answer = read(text)
    assert answer == Refused(reason)
    assert WORDS not in repr(answer) and WORDS not in reason.value


def test_rule_30_the_reasons_are_a_closed_set_of_fixed_words():
    assert [reason.value for reason in Refusal] == [
        "the reply isn't one JSON object",
        f"the reply is over {CONTENT_BYTES} bytes",
        "the draft is missing one of its parts",
        "the draft holds a part that isn't one of its own",
        "a part of the draft isn't of its shape",
        "what it may touch has an item of a kind that isn't declared",
        "the draft's flag isn't a case for the Warden",
        "what it may touch has an item of a kind only a module writes",
        "a part of the draft isn't what a proposal version holds",
        "the draft's tasks aren't one or more texts, each given once",
        "the model station couldn't check",
    ]


def test_rule_30_a_reply_of_exactly_the_bytes_allowed_is_read():
    text = reply()
    text += " " * (CONTENT_BYTES - len(text.encode()))
    assert len(text.encode()) == CONTENT_BYTES
    assert type(read(text)) is not Refused


def test_rule_30_an_unknown_kind_is_refused_by_name_not_taken_as_another():
    assert read(reply(may_touch=[["a file", "app/page.py"]])) == Refused(Refusal.UNKNOWN_KIND)


def test_rule_30_an_unknown_case_is_refused_not_kept():
    assert read(flag("too large")) == Refused(Refusal.UNKNOWN_CASE)


@pytest.mark.parametrize("limit", [0, -1, True, 1.0, None])
def test_rule_30_a_limit_its_setting_doesnt_allow_is_the_callers_mistake(limit):
    with pytest.raises(ValueError, match="proposal_size_limit"):
        read_draft(reply(), client=CLIENT, member=MEMBER, size_limit=limit)


def test_rule_30_a_list_of_many_items_is_read_in_full_before_it_is_counted():
    many = items(5) + [["a made-up kind", "app/page.py"]]
    assert read(reply(may_touch=many)) == Refused(Refusal.UNKNOWN_KIND)


def test_rule_30_a_folder_entry_is_refused_before_any_proposal_version_is_built(monkeypatch):
    def built(**_: object) -> None:
        raise AssertionError("a proposal version was built")

    monkeypatch.setattr(draft, "ProposalVersion", built)
    answer = read(reply(may_touch=[[FILE, f"app/{WORDS}/"]]))
    assert answer == Refused(Refusal.WRONG_SHAPE)
    assert WORDS not in repr(answer)


def test_rule_30_a_folder_entry_is_refused_ahead_of_a_part_only_the_version_would_refuse():
    folder = [[FILE, "app/pages/"]]
    assert read(reply(restatement=" ")) == Refused(Refusal.NOT_A_PROPOSAL)
    assert read(reply(may_touch=folder, restatement=" ")) == Refused(Refusal.WRONG_SHAPE)
