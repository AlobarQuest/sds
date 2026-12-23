"""Which of a manifest's direct dependencies this module doesn't update: the same answer
`spec_form` gives for each."""

import json

import pytest

from sds.checks.run_check import CouldntCheckError
from sds.modules.toolchain.npm import (
    Refusal,
    SpecForm,
    direct_dependencies,
    has_workspaces,
    refusals,
    spec_form,
)

MANIFEST = {
    "dependencies": {"left-pad": "^1.3.0", "loose": ">=1", "twice": "1.0.0", "Not npm": "1.0.0"},
    "devDependencies": {"is-odd": "~3.0.1", "twice": "1.0.0"},
}


def test_each_dependency_refused_is_named_with_why():
    assert refusals(json.dumps(MANIFEST)) == {
        "loose": Refusal.NOT_A_KEPT_FORM,
        "twice": Refusal.IN_MORE_THAN_ONE_SECTION,
        "Not npm": Refusal.NAME_NOT_NPMS_FORM,
    }


def test_the_rest_are_the_ones_spec_form_takes():
    text = json.dumps(MANIFEST)
    taken = direct_dependencies(text) - set(refusals(text))
    assert taken == {"left-pad", "is-odd"}
    assert all(isinstance(spec_form(text, name), SpecForm) for name in taken)


def test_workspaces_refuse_every_dependency():
    text = json.dumps({"workspaces": ["a"], "dependencies": {"left-pad": "1.3.0"}})
    assert has_workspaces(text) is True
    assert refusals(text) == {"left-pad": Refusal.HAS_WORKSPACES}
    assert has_workspaces(json.dumps(MANIFEST)) is False


@pytest.mark.parametrize("read", [refusals, has_workspaces])
def test_a_manifest_that_isnt_an_object_is_couldnt_check(read):
    with pytest.raises(CouldntCheckError):
        read("[]")
