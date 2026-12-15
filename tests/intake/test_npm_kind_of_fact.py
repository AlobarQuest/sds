"""The npm kind of fact's rule: the module says the kind of change from the two versions (D-118,
D-122), never a model."""

import pytest

from sds.intake.kinds_of_fact import KINDS_OF_FACT, NPM_NEWER_VERSION, CantTellError, kind_of_change
from sds.members_and_directives.kinds_of_change import (
    KINDS_OF_CHANGE,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)


def said(locked, latest):
    values = (("dependency", "left-pad"), ("locked", locked), ("latest", latest))
    return kind_of_change(NPM_NEWER_VERSION, values, KINDS_OF_CHANGE)


def test_it_is_declared():
    assert KINDS_OF_FACT.named(NPM_NEWER_VERSION.name) is NPM_NEWER_VERSION


@pytest.mark.parametrize(
    ("locked", "latest", "kind"),
    [
        ("1.3.0", "1.4.0", WITHIN_ITS_MAJOR_VERSION),
        ("1.3.0", "1.3.1", WITHIN_ITS_MAJOR_VERSION),
        ("1.3.0-beta.1", "1.3.0", WITHIN_ITS_MAJOR_VERSION),
        ("1.3.0", "2.0.0", TO_A_NEW_MAJOR_VERSION),
        ("0.9.9", "10.0.0", TO_A_NEW_MAJOR_VERSION),
        ("1.3.0", "1.3.0", None),
        ("2.0.0", "1.9.9", None),
    ],
)
def test_the_kind_of_change_comes_from_the_two_versions(locked, latest, kind):
    assert said(locked, latest) == kind


def test_a_version_that_isnt_semver_cant_tell():
    with pytest.raises(CantTellError):
        said("latest", "1.4.0")
