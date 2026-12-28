"""Each kind of entry has a sentence that says what happened and who did it, on the client's page
and the Warden's. The kinds, stages, facts, and modules are held by name, since they live in areas
Change Manager doesn't load, so these tests hold the names to the record's."""

import json

import pytest

from sds.change_manager.entry_text import (
    FACT_TEXT,
    KIND_TEXT,
    MODULE_TEXT,
    NO_WORDS,
    SENTENCES,
    STAGE_TEXT,
    TO_THE_CLIENT,
    TO_THE_WARDEN,
    moment,
    news,
    sentence,
)
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.instance.web.never_shown import rows_shown
from sds.make.attempt import MODULE as MAKES_MODULE
from sds.members_and_directives.kinds_of_change import (
    BACKUP,
    RESTART,
    ROTATION,
    SECURITY_PATCH,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.modules.github.round_write_call import MODULE as GITHUB
from sds.orchestrator.entries import CaseForTheWarden, Outcome, WhyRotate
from sds.orchestrator.kind_of_work import DOOR, KIND_FACTS
from sds.orchestrator.stages import Stage
from sds.record.bodies import KINDS
from sds.record.samples import every_kind

ROWS = json.loads(json.dumps(rows_shown(every_kind("a-work")), default=str))
CLIENT = {"by_kind": "a person at the client", "by_name": "someone"}
# Each fact whose value a sentence says: every one but the door, which the first entry says.
FACTS = [fact for fact in KIND_FACTS if fact is not DOOR]


def no_words(row):
    return sentence(row, TO_THE_CLIENT).endswith(NO_WORDS.removeprefix("{who}"))


def line(stage, outcome, *facts, **by):
    body = {"outcome": outcome, "line": "", "facts": [list(fact) for fact in facts]}
    return {"kind": "StageLine", "stage": stage, "by_kind": "an instance", "body": body} | by


def test_every_kind_the_record_holds_has_a_sentence_and_no_other():
    assert set(SENTENCES) == {kind.__name__ for kind in KINDS}
    assert {row["kind"] for row in ROWS} == set(SENTENCES)


@pytest.mark.parametrize("row", ROWS, ids=lambda row: row["kind"])
@pytest.mark.parametrize("voice", [TO_THE_CLIENT, TO_THE_WARDEN], ids=["client", "Warden"])
def test_each_sample_reads_as_a_sentence_without_its_kinds_name(row, voice):
    said = sentence(row, voice)
    assert not no_words(row)
    assert said[0].isupper() and said[-1] in ".”"
    assert row["kind"] not in said.split()


@pytest.mark.parametrize("row", ROWS, ids=lambda row: row["kind"])
def test_a_row_without_its_parts_gets_a_sentence_and_never_an_error(row):
    for body in (None, {}, [], {key: {"made": "up"} for key in row["body"]}):
        said = sentence(row | {"body": body, "name": None, "stage": "Made up"}, TO_THE_CLIENT)
        assert "{" not in said and row["kind"] not in said.split()


def test_an_unknown_kind_gets_a_plain_fallback_that_doesnt_name_it():
    row = {"kind": "MadeUpKind", "by_kind": "the Warden", "body": {}}
    assert sentence(row, TO_THE_CLIENT) == NO_WORDS.format(who="The Warden")
    assert sentence({}, TO_THE_CLIENT) == NO_WORDS.format(who="Someone")


def test_every_stage_has_what_happens_there():
    assert set(STAGE_TEXT) == {stage.value for stage in Stage}


def test_every_kind_of_change_is_in_words():
    kinds = (WITHIN_ITS_MAJOR_VERSION, TO_A_NEW_MAJOR_VERSION, SECURITY_PATCH)
    assert set(KIND_TEXT) == {kind.name for kind in (*kinds, ROTATION, RESTART, BACKUP)}


def test_each_module_is_named_as_its_calls_name_it():
    assert {SECRET_STORE, GITHUB, MAKES_MODULE} <= set(MODULE_TEXT)


def test_the_latest_news_after_a_refusal_is_the_refusal_and_not_the_empty_stages_after_it():
    refused = CLIENT | {"kind": "Answered", "name": "1", "body": {"answer": "refuse"}}
    moved = {"kind": "Moved", "stage": "Make", "by_kind": "an instance", "body": {}}
    needed_nothing = line("Make", Outcome.NOTHING_NEEDED.value)
    assert news([refused, moved, needed_nothing]) is refused
    assert news([moved]) is None


def test_a_stage_that_needed_nothing_and_gave_a_reason_is_news():
    why = ("why Propose ends the work", "the update is held")
    held = line("Propose", Outcome.NOTHING_NEEDED.value, why)
    assert news([held, line("Decide", Outcome.NOTHING_NEEDED.value)]) is held


def test_every_fact_a_sentence_says_is_one_the_orchestrator_gives_and_none_is_missing():
    given = {fact.said(value) for fact in FACTS for value in fact.values}
    assert set(FACT_TEXT) == given


@pytest.mark.parametrize("why", [each.value for each in WhyRotate])
def test_each_reason_to_replace_a_secret_has_words(why):
    row = {"kind": "SecretToRotate", "by_kind": "a module", "body": {"secret": "s", "why": why}}
    assert not no_words(row)


@pytest.mark.parametrize("case", [each.value for each in CaseForTheWarden])
def test_each_case_that_came_to_the_warden_has_words(case):
    assert not no_words({"kind": "CameToTheWarden", "by_kind": "a model", "body": {"case": case}})


@pytest.mark.parametrize("stage", [stage.value for stage in Stage])
@pytest.mark.parametrize("outcome", [Outcome.DONE, Outcome.NOTHING_NEEDED, Outcome.FAILED])
def test_each_stage_has_words_for_each_outcome_of_a_line(stage, outcome):
    assert not no_words(line(stage, outcome.value))


def test_decide_says_who_approved_only_when_its_line_does():
    said = sentence(line("Decide", "done", ("approved by", "a directive")), TO_THE_CLIENT)
    assert said.startswith("One of your directives")
    assert "directive" not in sentence(line("Decide", "done"), TO_THE_CLIENT)


def test_a_failed_stage_never_reads_as_done():
    assert sentence(line("Release", "failed"), TO_THE_CLIENT) == "The release didn't go through."


def test_a_reply_never_says_that_what_was_asked_went_well():
    row = {"kind": "Replied", "by_kind": "a module", "by_name": "github", "body": {}}
    said = sentence(row, TO_THE_CLIENT)
    assert said.startswith("SDS got an answer from its GitHub module")
    assert "technical detail" in said


@pytest.mark.parametrize(
    ("voice", "said"),
    [
        (TO_THE_CLIENT, "You refused proposal version 2. Your reason: “Not now.”"),
        (TO_THE_WARDEN, "The client refused proposal version 2. The client's reason: “Not now.”"),
    ],
    ids=["client", "Warden"],
)
def test_an_answer_names_who_gave_it_and_their_reason_as_the_reader_knows_them(voice, said):
    body = {"answer": "refuse", "reason": "Not now."}
    row = CLIENT | {"kind": "Answered", "name": "2", "body": body}
    assert sentence(row, voice) == said


def test_a_hold_says_the_app_was_put_back_only_when_it_was():
    held = {"kind": "Held", "stage": "Watch and report", "by_kind": "an instance"}
    back = sentence(held | {"body": {"commit": "1" * 40}}, TO_THE_CLIENT)
    still = sentence(held | {"body": {}}, TO_THE_CLIENT)
    assert "put back" in back and "still runs this release" not in back
    assert "still runs this release" in still


@pytest.mark.parametrize(
    ("at", "said"),
    [
        ("2026-12-01T10:37:00+02:00", "1 December 2026, 08:37 UTC"),
        ("not a time", None),
        ("0001-01-01T00:00:00+14:00", None),
        (None, None),
    ],
)
def test_the_time_is_said_in_words_or_not_at_all(at, said):
    assert moment({"at": at}) == said


def test_work_nothing_approved_says_so_as_its_latest_news():
    """A house rule switched off for the member ends the work at Decide, with no answer."""
    proposed = {"kind": "Proposed", "name": "1", "by_kind": "a module", "body": {}}
    nothing = line("Decide", Outcome.NOTHING_NEEDED.value)
    after = line("Make", Outcome.NOTHING_NEEDED.value)
    assert news([proposed, nothing, after]) is nothing
    assert sentence(nothing, TO_THE_CLIENT).startswith("Nothing was approved")


def test_release_never_says_the_change_is_live_since_it_may_not_be():
    said = sentence(line("Release", "done"), TO_THE_CLIENT)
    assert said.endswith("whether anything went live.")


@pytest.mark.parametrize("kind", ["Cancelled", "Closed"])
def test_an_ending_with_an_account_says_where_to_read_what_was_done(kind):
    row = {"kind": kind, "name": "", "by_kind": "the Warden", "body": {"account": "made up"}}
    pointer = "The technical detail says what SDS had done by then."
    assert pointer in sentence(row, TO_THE_CLIENT)
    assert pointer not in sentence(row | {"body": {}}, TO_THE_CLIENT)
