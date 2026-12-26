"""A work's title says what it does, worked out from its entries: a page's list and the work itself
give the same one."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from sds.members_and_directives.kinds_of_change import (
    BACKUP,
    RESTART,
    SECURITY_PATCH,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.orchestrator.entries import Happened, Proposed, Requested, SecretToRotate
from sds.propose.dependency import Dependency
from sds.record.samples import VERSION_WITH_A_DEPENDENCY, every_kind
from sds.record.work_title import MOST_WORDS, title_of

# The next day already, where its zone is.
BEGAN = datetime(2026, 3, 6, 1, tzinfo=timezone(timedelta(hours=3)))
SAMPLES = every_kind("a-work")


def sample(kind):
    return next(entry for entry in SAMPLES if type(entry) is kind)


def happened(kind):
    return replace(sample(Happened), member="shop", kind=kind, at=BEGAN)


def proposed(number, dependency):
    version = replace(VERSION_WITH_A_DEPENDENCY, dependency=dependency)
    by_a_module = [e for e in SAMPLES if type(e) is Proposed and e.version.kind is not None]
    return replace(by_a_module[0], number=number, version=version)


DJANGO = Dependency(name="Django", old="5.1.2", new="5.1.3")
LATER = Dependency(name="Django", old="5.1.2", new="5.1.4")


@pytest.mark.parametrize(
    ("entries", "title"),
    [
        (
            [happened(WITHIN_ITS_MAJOR_VERSION.name), proposed(1, DJANGO)],
            "Update Django from 5.1.2 to 5.1.3 on shop",
        ),
        (
            [happened(TO_A_NEW_MAJOR_VERSION.name), proposed(1, DJANGO), proposed(2, LATER)],
            "Update Django from 5.1.2 to 5.1.4 on shop",
        ),
        (
            [happened(SECURITY_PATCH.name), proposed(1, DJANGO)],
            "Patch Django from 5.1.2 to 5.1.3 on shop",
        ),
        ([happened(WITHIN_ITS_MAJOR_VERSION.name)], "Update a dependency of shop, 5 March 2026"),
        ([happened(SECURITY_PATCH.name)], "Patch a security problem in shop, 5 March 2026"),
        ([happened(RESTART.name), proposed(1, None)], "Restart the app of shop, 5 March 2026"),
        ([happened(BACKUP.name)], "Back up the databases of shop, 5 March 2026"),
        ([happened("a kind made up")], "Work on shop, 5 March 2026"),
        ([], "Work"),
    ],
)
def test_a_title_says_what_the_work_does(entries, title):
    assert title_of(entries) == title


def test_a_rotation_names_its_secret():
    entry = replace(sample(SecretToRotate), secret="model_secret", at=BEGAN)
    assert title_of([entry]) == "Replace SDS's own secret model_secret, 5 March 2026"


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("Make the\n  logo bigger. ", "Make the logo bigger"),
        ("word " * 40, "word " * 19 + "word…"),
        ("x" * 200, "x" * MOST_WORDS + "…"),
    ],
    ids=["on one line", "cut after a word", "one long word"],
)
def test_a_request_goes_by_the_clients_own_words(text, shown):
    entry = replace(sample(Requested), member="shop", text=text)
    assert title_of([entry]) == f"Request for shop: {shown}"
