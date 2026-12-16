"""A proposal version's fingerprint: SHA-256 of a stated encoding of its stored content alone."""

import hashlib
import json
from dataclasses import replace

import pytest

from sds.identity_and_secrets.values import Fingerprint
from sds.propose.advisory import Advisory
from sds.propose.dependency import Dependency
from sds.propose.proposal_version import PARTS, ProposalVersion, encoding_of, fingerprint
from sds.propose.setting_value import SettingValue
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.record.samples import VERSION

OTHER_LIST = WhatItMayTouch(((ItemKind.DATABASE, "another"),))
DEPENDENCY = Dependency(name="dep-zq31", old="7.31.4-zq", new="8.0.0")
ADVISORY = Advisory(ids=("1096302",), vulnerable="<8.0.0")


def test_the_encoding_is_the_one_stated():
    version = replace(
        VERSION,
        restatement="é\n",
        may_touch=WhatItMayTouch(((ItemKind.FILE_PATH, "a/b.py"), (ItemKind.SETTING, "S"))),
        breaks_asked_for=(),
        follow_ups=("f",),
    )
    assert version.encoding() == (
        '{"restatement":"é\\n","what_would_change":"a page and a link",'
        '"may_touch":[["a file path in the member","a/b.py"],["a named setting","S"]],'
        '"client":"a client: \\"é\\"","member":"member-1, \U0001f600",'
        '"what_the_client_sees":"an invoices page","breaks_asked_for":[],"follow_ups":["f"],'
        '"kind":null,"dependency":null,"advisory":null,"settings":[]}'
    )


def test_a_kind_is_encoded_as_its_name():
    assert (
        replace(VERSION, kind="kind-made-up")
        .encoding()
        .endswith(',"kind":"kind-made-up","dependency":null,"advisory":null,"settings":[]}')
    )


def test_the_fingerprint_is_the_sha256_of_the_encoding_as_utf_8():
    expected = hashlib.sha256(VERSION.encoding().encode("utf-8")).hexdigest()
    assert fingerprint(VERSION) == Fingerprint(expected)


def test_the_keys_are_in_their_fixed_order_whatever_order_the_content_is_given_in():
    content = VERSION.content()
    backwards = dict(reversed(content.items()))
    assert list(backwards) != list(PARTS)
    assert encoding_of(backwards) == VERSION.encoding()
    assert list(json.loads(VERSION.encoding())) == list(PARTS)


@pytest.mark.parametrize(
    "content",
    [
        {name: value for name, value in VERSION.content().items() if name != "follow_ups"},
        {name: value for name, value in VERSION.content().items() if name != "kind"},
        VERSION.content() | {"number": 1},
        VERSION.content() | {"fingerprint": "x"},
    ],
)
def test_content_without_exactly_its_parts_has_no_encoding(content):
    with pytest.raises(ValueError, match="exactly its parts"):
        encoding_of(content)


CHANGED = {
    "restatement": "Add another page",
    "what_would_change": "another page",
    "may_touch": OTHER_LIST,
    "client": "another client",
    "member": "another member",
    "what_the_client_sees": "another page",
    "breaks_asked_for": ("another break",),
    "follow_ups": ("another follow-up",),
    "kind": "kind-made-up",
    "dependency": DEPENDENCY,
    "advisory": ADVISORY,
    "settings": (SettingValue(name="PAGE_SIZE", value="50"),),
}


def test_every_part_is_changed_here():
    assert set(CHANGED) == set(PARTS)


@pytest.mark.parametrize("part", CHANGED)
def test_each_part_changes_the_fingerprint(part):
    assert fingerprint(replace(VERSION, **{part: CHANGED[part]})) != fingerprint(VERSION)


@pytest.mark.parametrize("part", ["breaks_asked_for", "follow_ups"])
def test_an_empty_list_and_a_filled_one_differ(part):
    assert fingerprint(replace(VERSION, **{part: ()})) != fingerprint(VERSION)


def test_a_version_with_a_kind_and_one_with_another_differ():
    assert fingerprint(replace(VERSION, kind="one-kind")) != fingerprint(
        replace(VERSION, kind="another-kind")
    )


def test_the_order_of_a_list_of_texts_matters():
    reordered = replace(VERSION, follow_ups=VERSION.follow_ups[::-1])
    assert fingerprint(reordered) != fingerprint(VERSION)


def test_the_order_of_what_it_may_touch_matters():
    reordered = replace(VERSION, may_touch=WhatItMayTouch(VERSION.may_touch.items[::-1]))
    assert fingerprint(reordered) != fingerprint(VERSION)


def test_the_same_content_gives_the_same_fingerprint():
    assert fingerprint(replace(VERSION)) == fingerprint(VERSION)


def test_a_part_moved_into_another_changes_the_fingerprint():
    """The encoding keeps each part apart, so text can't move across a boundary unseen."""
    one = replace(VERSION, client="a", member="bc")
    other = replace(VERSION, client="ab", member="c")
    assert fingerprint(one) != fingerprint(other)


def test_a_dependency_is_encoded_before_the_advisory_as_its_name_and_versions_in_that_order():
    assert (
        replace(VERSION, dependency=DEPENDENCY)
        .encoding()
        .endswith(
            ',"kind":null,"dependency":{"name":"dep-zq31","old":"7.31.4-zq","new":"8.0.0"},'
            '"advisory":null,"settings":[]}'
        )
    )
    assert PARTS[-3:] == ("dependency", "advisory", "settings")


def test_an_advisory_is_encoded_before_the_settings_as_its_ids_and_range_in_that_order():
    assert (
        replace(VERSION, advisory=ADVISORY)
        .encoding()
        .endswith(',"advisory":{"ids":["1096302"],"vulnerable":"<8.0.0"},"settings":[]}')
    )


@pytest.mark.parametrize(
    "changed",
    [
        {"name": "dep-zq32"},
        {"old": "7.31.5-zq"},
        {"new": "8.0.1"},
        {"old": "8.0.0", "new": "7.31.4-zq"},
    ],
)
def test_each_of_a_dependency_s_values_changes_the_fingerprint(changed):
    one = replace(VERSION, dependency=DEPENDENCY)
    other = replace(VERSION, dependency=replace(DEPENDENCY, **changed))
    assert fingerprint(one) != fingerprint(other)


def test_a_dependency_and_none_differ():
    assert fingerprint(replace(VERSION, dependency=DEPENDENCY)) != fingerprint(VERSION)


def test_a_fixed_version_s_fingerprint_never_moves():
    """Pinned when the settings joined the content (D-160), and again when the advisory joined it
    (house rule 7, HQ's call of 2026-12-16): the record names such fingerprints."""
    version = ProposalVersion(
        restatement="Add a café page",
        what_would_change="a page ☕",
        may_touch=WhatItMayTouch(
            ((ItemKind.FILE_PATH, "app/café.py"), (ItemKind.SETTING, "PAGE_SIZE"))
        ),
        client="client-é",
        member="member-1",
        what_the_client_sees="a café page",
        breaks_asked_for=("the old page",),
        follow_ups=("a second page",),
        kind="kind-made-up",
        dependency=DEPENDENCY,
        advisory=ADVISORY,
        settings=(SettingValue(name="PAGE_SIZE", value="50 ☕"),),
    )
    assert fingerprint(version) == Fingerprint(
        "7018f7998b31b479da21a26a42e71072511d76282f82ddcf25f85e93c422a35e"
    )
