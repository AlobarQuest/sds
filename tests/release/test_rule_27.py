"""Rule 27 at Release: the write names exactly the candidate Verify checked in this round, and its
base. A reply of an earlier round never answers this round's call, and a reply about another
candidate or verified commit is couldn't check."""

import pytest

from sds.modules.github import put_call
from sds.release.stage import CouldntCheckError
from tests.release.conftest import (
    ANSWERS,
    BASE,
    COMMIT,
    EARLIER_BASE,
    EARLIER_COMMIT,
    WORK,
    AtRelease,
    put_reply,
)


def test_rule_27_the_ask_names_this_rounds_candidate_and_its_base():
    returned = AtRelease(round=2).run()
    assert returned.call is not None
    assert put_call.asked(returned.call.ask) == (COMMIT, BASE)


def test_rule_27_an_earlier_rounds_reply_never_answers_this_rounds_call():
    reply = put_reply(ANSWERS["done"], EARLIER_COMMIT, EARLIER_BASE)
    returned = AtRelease(round=2).reply(reply, round=1).run()
    assert returned.call is not None
    assert put_call.asked(returned.call.ask) == (COMMIT, BASE)


@pytest.mark.parametrize(
    ("candidate", "verified"),
    [
        (EARLIER_COMMIT, BASE),
        (COMMIT, EARLIER_BASE),
        (BASE, COMMIT),
        (EARLIER_COMMIT, EARLIER_BASE),
    ],
)
def test_rule_27_a_reply_about_another_candidate_or_base_is_couldnt_check(candidate, verified):
    reply = put_reply(ANSWERS["done"], candidate, verified)
    raised = AtRelease(round=2).reply(reply).raised(CouldntCheckError)
    assert str(raised).startswith(f"{WORK}: Release couldn't check the write's reply")
    assert EARLIER_COMMIT not in str(raised)


def test_rule_27_a_later_rounds_reply_never_answers_an_earlier_rounds_call():
    returned = AtRelease(round=1).reply(put_reply(ANSWERS["done"]), round=2).run()
    assert returned.call is not None
    assert put_call.asked(returned.call.ask) == (COMMIT, BASE)
