"""Rule 30: everything that arrives from outside is checked before it's used. The landlord's kept
list, given as a file, is refused unless it's whole, the client's, and of the app and databases the
member's file names; nothing is asked, proposed, or cut short."""

import json

import pytest

from sds.members_and_directives.onboarding_file import OnboardingFileError
from sds.members_and_directives.take_over_proposed import LONGEST_NAME, LONGEST_REASON, MOST_ITEMS
from tests.members_and_directives.onboarding.conftest import (
    CREATES,
    DATABASE,
    FOOTPRINT,
    NO_CREATES,
)
from tests.members_and_directives.onboarding.take_over.conftest import (
    ANOTHER_ID,
    APP_ID,
    DATABASE_ID,
    TAKES_OVER,
    TAKES_TWO,
    kept_list,
    proof,
    text_of,
)

MADE_UP = "zz-made-up"


@pytest.fixture
def refusal(run, record, landlord):
    """The reason a run is refused for, with nothing asked or added."""

    def refused(kept, text=TAKES_OVER):
        with pytest.raises(OnboardingFileError) as refusal:
            run(text, kept=kept)
        assert (landlord.asked, record.kept) == ([], [])
        assert MADE_UP not in str(refusal.value)
        return str(refusal.value)

    return refused


@pytest.mark.parametrize("text", ["", "[]", '{"a": 1, "a": 2}', "[" * 100_000])
def test_rule_30_a_file_that_isnt_one_object_is_refused(refusal, text):
    assert "isn't one JSON object" in refusal(text)


@pytest.mark.parametrize("where", ["file", "list"])
def test_rule_30_another_clients_list_is_refused(refusal, kept, where):
    (kept if where == "file" else kept["list"])["client"] = MADE_UP
    assert "another client's" in refusal(text_of(kept))


def test_rule_30_a_list_changed_since_its_fingerprint_is_refused(refusal, kept):
    changed = json.loads(text_of(kept))
    changed["list"]["networks"]["joined"].append(MADE_UP)
    assert "its fingerprint isn't its list's" in refusal(json.dumps(changed))


@pytest.mark.parametrize(
    ("path", "value", "why"),
    [
        (("app", "name"), " ", "the app's name blank"),
        (("app", "name"), MADE_UP * LONGEST_NAME, f"more than {LONGEST_NAME} characters"),
        (("source",), {"couldnt_check": "x" * (LONGEST_REASON + 1)}, "more than 65536 characters"),
        (("settings",), [f"S{n}" for n in range(MOST_ITEMS + 1)], "more than 1000 items"),
        (("settings",), ["not a name"], "a setting's name"),
        (("storage", 0, "kind"), MADE_UP, "isn't one of those it can be"),
        (("databases", 0, "version"), "", "a database's version blank"),
        (("made_up",), MADE_UP, "something more"),
        (("other_database_hosts",), None, "other_database_hosts"),
    ],
    ids=str,
)
def test_rule_30_a_value_the_record_wouldnt_take_is_refused_plainly(
    refusal, kept, path, value, why
):
    held = kept["list"]
    for part in path[:-1]:
        held = held[part]
    held[path[-1]] = value
    assert why in refusal(text_of(kept))


def test_rule_30_hosts_the_list_says_nothing_of_are_refused_not_shown_as_none(refusal, kept):
    del kept["list"]["other_database_hosts"]
    assert "it has no other_database_hosts" in refusal(text_of(kept))


@pytest.mark.parametrize(
    "proofs",
    [
        [],
        [proof(DATABASE_ID), proof(ANOTHER_ID)],
        [proof(DATABASE_ID), proof(DATABASE_ID)],
        [proof(ANOTHER_ID)],
    ],
)
def test_rule_30_proofs_that_arent_one_for_each_database_are_refused(refusal, kept, proofs):
    kept["proofs"] = proofs
    assert "one for each database" in refusal(text_of(kept))


def test_rule_30_a_proof_with_an_answer_nobody_gives_is_refused(refusal, kept):
    kept["proofs"] = [proof(DATABASE_ID, MADE_UP, MADE_UP)]
    assert "isn't one of those it can be" in refusal(text_of(kept))


@pytest.mark.parametrize(
    ("text", "databases", "why"),
    [
        (TAKES_OVER.replace(APP_ID, MADE_UP), [DATABASE_ID], "its app isn't the one"),
        (TAKES_OVER, [DATABASE_ID, ANOTHER_ID], "it has a database"),
        (TAKES_TWO, [DATABASE_ID], "it lacks a database"),
        (TAKES_OVER.replace(DATABASE_ID, APP_ID), [DATABASE_ID], "gives an id twice"),
        (TAKES_TWO.replace(ANOTHER_ID, DATABASE_ID), [DATABASE_ID], "gives an id twice"),
        (TAKES_OVER.replace(f'databases = ["{DATABASE}"]\n', ""), [DATABASE_ID], "just the foot"),
        (TAKES_TWO.replace(f'{DATABASE} = "{DATABASE_ID}", ', ""), [ANOTHER_ID], "just the foot"),
        (TAKES_OVER.replace('"example-app"', '"another-app"'), [DATABASE_ID], "another repository"),
        (TAKES_OVER.replace(CREATES.split("app = ")[0], CREATES), [DATABASE_ID], "can't create"),
    ],
)
def test_rule_30_a_list_that_isnt_of_the_files_app_and_databases_is_refused(
    refusal, text, databases, why
):
    assert why in refusal(text_of(kept_list(databases)), text)


def test_rule_30_the_list_and_the_files_ids_are_given_together(refusal, kept):
    assert "isn't given" in refusal(None)
    assert "has no takes_over" in refusal(text_of(kept), NO_CREATES)
    assert "has no takes_over" in refusal(text_of(kept), FOOTPRINT)
