"""The manifest's direct dependencies: each name in its dependency sections, and none of its peers."""

import json

import pytest

from sds.checks.run_check import CouldntCheckError
from sds.modules.toolchain.npm import direct_dependencies


def test_each_section_gives_its_names_and_peers_give_none():
    manifest = {
        "dependencies": {"left-pad": "^1.3.0"},
        "devDependencies": {"@types/node": "20.1.0"},
        "optionalDependencies": {"fsevents": "~2.3.0"},
        "peerDependencies": {"react": "^18.0.0"},
    }
    assert direct_dependencies(json.dumps(manifest)) == {"left-pad", "@types/node", "fsevents"}


def test_a_manifest_with_no_sections_names_none():
    assert direct_dependencies('{"name": "example-app"}') == frozenset()


@pytest.mark.parametrize(
    "manifest",
    ["not json", "[]", '{"dependencies": []}', '{"dependencies": {"a": 1}}', '{"a": 1, "a": 2}'],
)
def test_a_manifest_of_another_shape_is_couldnt_check(manifest):
    with pytest.raises(CouldntCheckError):
        direct_dependencies(manifest)
