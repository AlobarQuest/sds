"""Rule 30, the spec form read's part: a reply from the toolchain module is outside what Make holds,
so `read_reply` checks every part before it's used, and refuses anything else with fixed words that
never repeat the reply."""

import json

import pytest

from sds.modules.github.answers import CouldntCheck
from sds.modules.toolchain.npm import Refusal
from sds.modules.toolchain.spec_form_call import ask, read_reply
from tests.modules.toolchain.conftest import NAME, SCOPED
from tests.modules.toolchain.spec_form.conftest import COMMIT, OTHER_COMMIT

ASK = ask(NAME, COMMIT)
MARK = "zz-made-up-mark"


def body(**changed: object) -> str:
    """A form reply, with `changed` keys replaced; None leaves a key out."""
    whole = {"name": NAME, "commit": COMMIT, "answer": "form", "form": "^"} | changed
    return json.dumps({key: value for key, value in whole.items() if value is not None})


def refused_with(text: object) -> str:
    with pytest.raises(CouldntCheck) as refused:
        read_reply(text, ASK)
    reason = str(refused.value)
    assert MARK not in reason
    return reason


@pytest.mark.parametrize("text", [None, 7, b"{}", [body()]])
def test_rule_30_a_reply_that_isnt_text_is_refused(text):
    refused_with(text)


@pytest.mark.parametrize("text", ["", MARK, "[]", '"form"', '{"answer": NaN}'])
def test_rule_30_a_reply_that_isnt_one_json_object_is_refused(text):
    refused_with(text)


def test_rule_30_a_key_written_twice_is_refused():
    refused_with(body()[:-1] + ', "form": "~"}')


@pytest.mark.parametrize("missing", ["name", "commit", "answer", "form"])
def test_rule_30_a_missing_key_is_refused(missing):
    refused_with(body(**{missing: None}))


@pytest.mark.parametrize(
    "extra",
    [{"refusal": Refusal.NOT_FOUND.value}, {"reason": MARK}, {"manifest": MARK}, {"spec": MARK}],
)
def test_rule_30_an_extra_key_is_refused(extra):
    refused_with(body(**extra))


@pytest.mark.parametrize("answer", ["no manifest", "couldn't check"])
def test_rule_30_an_answer_without_a_field_that_holds_one_is_refused(answer):
    refused_with(body(answer=answer))


def test_rule_30_a_refusal_with_a_form_is_refused():
    refused_with(body(answer="refused"))


@pytest.mark.parametrize("name", [SCOPED, "other"])
def test_rule_30_a_reply_for_another_name_is_refused(name):
    refused_with(body(name=name))


def test_rule_30_a_reply_for_another_commit_is_refused():
    refused_with(body(commit=OTHER_COMMIT))


@pytest.mark.parametrize("name", [MARK + " !", 7, [NAME], ""])
def test_rule_30_a_name_that_isnt_npms_form_is_refused(name):
    refused_with(body(name=name))


@pytest.mark.parametrize("commit", [MARK, 7, "A" * 40, "a" * 39])
def test_rule_30_a_commit_that_isnt_one_is_refused(commit):
    refused_with(body(commit=commit))


@pytest.mark.parametrize("answer", [MARK, "FORM", 1, ["form"], "the answer"])
def test_rule_30_an_answer_outside_its_set_is_refused(answer):
    refused_with(body(answer=answer))


@pytest.mark.parametrize("form", [MARK, ">=", "^1.0.0", 0, ["^"]])
def test_rule_30_a_form_outside_its_set_is_refused(form):
    refused_with(body(form=form))


@pytest.mark.parametrize("refusal", [MARK, "NOT_FOUND", 3, [Refusal.NOT_FOUND.value]])
def test_rule_30_a_refusal_outside_its_set_is_refused(refusal):
    refused_with(body(answer="refused", form=None, refusal=refusal))
