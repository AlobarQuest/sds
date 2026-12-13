"""Rule 30, the npm toolchain module's part: a member's manifest, from outside SDS, is checked
before it's used. Text that isn't a JSON object, or a dependency section that isn't an object of
text values, is couldn't check; it never raises anything else and is never read as refused."""

import json

import pytest

from sds.checks.run_check import CouldntCheckError
from sds.modules.toolchain.npm import spec_form
from tests.modules.toolchain.conftest import NAME, PEER, SECTIONS, manifest, with_spec


@pytest.mark.parametrize(
    "text", ["", "{", "not json", "{'dependencies': {}}", "NaN", "[" * 100_000]
)
def test_rule_30_text_that_isnt_json_is_couldnt_check(text):
    with pytest.raises(CouldntCheckError, match="isn't JSON"):
        spec_form(text, NAME)


@pytest.mark.parametrize("text", ["[]", '["dependencies"]', "null", "1", '"text"', "true"])
def test_rule_30_json_that_isnt_an_object_is_couldnt_check(text):
    with pytest.raises(CouldntCheckError, match="isn't a JSON object"):
        spec_form(text, NAME)


@pytest.mark.parametrize("text", [None, b"{}", 7])
def test_rule_30_a_manifest_that_isnt_text_is_couldnt_check(text):
    with pytest.raises(CouldntCheckError, match="isn't text"):
        spec_form(text, NAME)


@pytest.mark.parametrize("section", [*SECTIONS, PEER])
@pytest.mark.parametrize("value", [[NAME], "1.0.0", None, 1])
def test_rule_30_a_section_that_isnt_an_object_is_couldnt_check(section, value):
    with pytest.raises(CouldntCheckError, match="isn't an object of text values"):
        spec_form(manifest(**{section: value}), NAME)


@pytest.mark.parametrize("section", [*SECTIONS, PEER])
@pytest.mark.parametrize("spec", [1, None, ["1.0.0"], {"version": "1.0.0"}, True])
def test_rule_30_a_spec_that_isnt_text_is_couldnt_check(section, spec):
    with pytest.raises(CouldntCheckError, match="isn't an object of text values"):
        spec_form(with_spec(spec, section), NAME)


def test_rule_30_another_dependencys_spec_that_isnt_text_is_couldnt_check():
    text = manifest(dependencies={NAME: "1.0.0", "other": 1})
    with pytest.raises(CouldntCheckError, match="isn't an object of text values"):
        spec_form(text, NAME)


@pytest.mark.parametrize(
    "text",
    [
        '{"dependencies": {"left-pad": "1.0.0"}, "dependencies": {}}',
        '{"dependencies": {"left-pad": "latest", "left-pad": "1.0.0"}}',
    ],
)
def test_rule_30_a_key_written_twice_is_couldnt_check(text):
    assert json.loads(text)  # Python's own parse keeps the last, silently.
    with pytest.raises(CouldntCheckError, match="twice"):
        spec_form(text, NAME)
