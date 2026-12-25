"""A closed work's page says what the close left behind, on the client's view and the Warden's,
from the record through the real instance: a change merged and not live, each setting changed and
not deployed by its name, both, or that SDS couldn't check; and nothing in any other case."""

import pytest

from sds.change_manager.page_text import (
    MERGE_COULDNT_CHECK,
    MERGED_NOT_LIVE,
    SETTINGS_COULDNT_CHECK,
    SETTINGS_NOT_DEPLOYED,
)
from sds.orchestrator.calls import Reply
from tests.instance.web.wardens_read.a_rotation.conftest import rotated
from tests.orchestrator.conftest import Flow
from tests.release.after_the_merge.sets.conftest import FIRST, REFUSED_SET, SET_FIRST, SET_SECOND
from tests.release.conftest import ANSWERS, MEMBER, MODULE_ACTOR, AtRelease, put_reply
from tests.release.not_deployed.conftest import closed
from tests.release.not_deployed.settings.conftest import ran_to

SENTENCES = (MERGED_NOT_LIVE, MERGE_COULDNT_CHECK, SETTINGS_NOT_DEPLOYED, SETTINGS_COULDNT_CHECK)
MERGED = AtRelease().reply(put_reply(ANSWERS["done"])).entries()
UNREADABLE = AtRelease().reply(Reply(MODULE_ACTOR, "not a reply", acted_on=(MEMBER,))).entries()


def with_sets(name, answer, steps):
    flow = ran_to(name, {name: answer}, steps=steps).flow
    return tuple(flow.record.entries(flow.work))


# What the record holds, and which sentences the page of it has.
CASES = {
    "merged": (closed(MERGED), {MERGED_NOT_LIVE}),
    "merged and a setting changed": (
        closed(with_sets(SET_SECOND, REFUSED_SET, 2)),
        {MERGED_NOT_LIVE, SETTINGS_NOT_DEPLOYED},
    ),
    "merged and the settings unknown": (
        closed(with_sets(SET_FIRST, None, 0)),
        {MERGED_NOT_LIVE, SETTINGS_COULDNT_CHECK},
    ),
    "the merge unknown": (closed(UNREADABLE), {MERGE_COULDNT_CHECK}),
    "nothing merged": (closed(AtRelease().entries()), set()),
    "merged and not closed": (MERGED, set()),
}


@pytest.fixture(params=[0, 1], ids=["the client's", "the Warden's"])
def page_of(people, record, request):
    """The page of the work the record holds, on one person's view."""

    def of(work):
        flow = Flow()
        flow.record = record
        flow.work = work
        flow.now = max(entry.at for entry in record.kept)
        return people(flow)[request.param].page().text

    return of


def said_on(text):
    return {sentence for sentence in SENTENCES if sentence in text}


@pytest.mark.parametrize("case", CASES)
def test_each_sentence_is_on_the_page_in_its_case_and_no_other(page_of, record, case):
    entries, sentences = CASES[case]
    record.kept.extend(entries)
    assert said_on(page_of(entries[0].work)) == sentences


def test_the_setting_changed_is_named_and_the_one_refused_isnt(page_of, record):
    entries, _ = CASES["merged and a setting changed"]
    record.kept.extend(entries)
    assert f"{SETTINGS_NOT_DEPLOYED} {FIRST}." in page_of(entries[0].work)


def test_a_rotation_closed_at_release_left_nothing_to_say(page_of, record):
    flow = rotated(record, "closed at Release")
    assert said_on(page_of(flow.work)) == set()
