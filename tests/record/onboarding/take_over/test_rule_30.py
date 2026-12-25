"""Rule 30: everything that arrives from outside is checked before it's used. What a takeover would
take comes from the hosting, so it's read back strictly: an unknown field, a wrong type, or a value
past its limit is refused."""

import pytest

from sds.members_and_directives.take_over_proposed import (
    LONGEST_DOMAIN,
    LONGEST_NAME,
    LONGEST_PATH,
    LONGEST_REASON,
    MOST_ITEMS,
)
from sds.record.errors import UnreadableEntryError
from tests.record.onboarding.take_over.conftest import UNCHECKED, WHOLE, proposed_of


def put(body, path, value):
    """`body`, with what's at `path` in its takeover changed to `value`."""
    held = body["take_over"]
    for part in path[:-1]:
        held = held[part]
    held[path[-1]] = value
    return body


@pytest.mark.parametrize("given", [WHOLE, UNCHECKED], ids=["whole", "unchecked"])
def test_rule_30_a_takeover_comes_back_from_its_body_whole(given):
    assert proposed_of(given).content() == given


OBJECTS = [
    (),
    ("app",),
    ("source",),
    ("other_database_hosts", 0),
    ("storage", 0),
    ("databases", 0),
    ("databases", 0, "backup"),
]


@pytest.mark.parametrize("path", OBJECTS, ids=str)
def test_rule_30_a_field_nobody_stated_is_refused(body, path):
    with pytest.raises((UnreadableEntryError, ValueError)):
        proposed_of(put(body, (*path, "made_up"), "x"))


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("app", "uuid"), "Not A Uuid"),
        (("app", "name"), 7),
        (("app", "name"), "a\nb"),
        (("app", "name"), {"couldnt_check": ""}),
        (("app", "name"), {"couldnt_check": "why", "more": "x"}),
        (("source",), None),
        (("source", "branch"), None),
        (("domains",), "https://app.example.test"),
        (("domains",), [7]),
        (("settings",), ["NOT-A-NAME"]),
        (("settings",), {"couldnt_check": 7}),
        (("other_database_hosts",), {"couldnt_check": "why"}),
        (("other_database_hosts", 0, "settings"), []),
        (("settings_whose_host_couldnt_be_checked",), ["a=b"]),
        (("storage", 0, "kind"), "drive"),
        (("storage", 0, "name"), ""),
        (("storage", 0, "host_path"), 7),
        (("databases", 0, "version"), 16),
        (("databases", 0, "backup"), None),
        (("databases", 0, "backup", "answer"), "fine"),
        (("databases", 0, "backup", "answer"), "failed"),
        (("databases", 0, "backup", "reason"), "a pass gives none"),
        (("list_fingerprint",), "ab"),
    ],
    ids=str,
)
def test_rule_30_a_value_of_the_wrong_type_or_shape_is_refused(body, path, value):
    with pytest.raises((UnreadableEntryError, ValueError)):
        proposed_of(put(body, path, value))


@pytest.mark.parametrize(
    ("path", "longest"),
    [
        (("app", "name"), LONGEST_NAME),
        (("source", "repository"), LONGEST_NAME),
        (("source", "branch"), LONGEST_NAME),
        (("domains", 0), LONGEST_DOMAIN),
        (("other_database_hosts", 0, "host"), 253),
        (("settings", 0), 128),
        (("storage", 0, "name"), LONGEST_NAME),
        (("storage", 0, "mount_path"), LONGEST_PATH),
        (("storage", 0, "host_path"), LONGEST_PATH),
        (("databases", 0, "engine"), LONGEST_NAME),
        (("databases", 0, "version"), LONGEST_NAME),
        (("source",), LONGEST_REASON),
    ],
    ids=str,
)
def test_rule_30_text_is_read_to_its_limit_and_refused_past_it(body, path, longest):
    def given(length):
        return {"couldnt_check": "x" * length} if path == ("source",) else "x" * length

    assert proposed_of(put(body, path, given(longest)))
    with pytest.raises(UnreadableEntryError):
        proposed_of(put(body, path, given(longest + 1)))


def test_rule_30_a_list_is_read_to_its_limit_and_refused_past_it(body):
    names = [f"SETTING_{number}" for number in range(MOST_ITEMS + 1)]
    assert proposed_of(put(body, ("settings",), names[:-1]))
    with pytest.raises(UnreadableEntryError):
        proposed_of(put(body, ("settings",), names))


@pytest.mark.parametrize("part", ["databases", "other_database_hosts"])
def test_rule_30_a_database_or_a_host_given_twice_is_refused(body, part):
    with pytest.raises(UnreadableEntryError):
        proposed_of(put(body, (part,), body["take_over"][part] * 2))


def test_rule_30_hosts_of_settings_that_werent_read_are_refused(body):
    with pytest.raises(UnreadableEntryError):
        proposed_of(put(body, ("settings",), {"couldnt_check": "why"}))


def test_rule_30_a_takeover_that_doesnt_fit_its_proposal_is_refused(body):
    app = {"branch": "main", "port": 3000, "cpu_millicores": 500, "memory_mib": 256}
    with pytest.raises(UnreadableEntryError):
        proposed_of(body | {"creates": {"app": app, "databases": []}})
    with pytest.raises(UnreadableEntryError):
        proposed_of(body | {"footprint": body["footprint"] | {"deploys": None}})
    database = {"name": "database-resource-1", "cpu_millicores": 250, "memory_mib": 256}
    with pytest.raises(UnreadableEntryError):
        proposed_of(body | {"creates": {"app": None, "databases": [database]}})
    with pytest.raises(UnreadableEntryError):
        proposed_of(body | {"footprint": body["footprint"] | {"databases": []}})
