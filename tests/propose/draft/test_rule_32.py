"""Rule 32 at Propose: the size limit only narrows what the code allows, and has no default."""

import pytest

from sds.instance.declarations import Declarations
from sds.instance.settings import SettingsRefusedError, read_settings
from sds.propose.size_limit import MOST_ITEMS, SIZE_LIMIT


def _read(tmp_path, value):
    path = tmp_path / "configuration.toml"
    path.write_text(f"proposal_size_limit = {value}\n")
    return read_settings(path, Declarations([SIZE_LIMIT]))


@pytest.mark.parametrize("value", [1, 40, MOST_ITEMS])
def test_rule_32_a_limit_the_code_allows_is_read(tmp_path, value):
    assert _read(tmp_path, value).value_of(SIZE_LIMIT) == value


@pytest.mark.parametrize("value", [0, -1, MOST_ITEMS + 1, 10**18])
def test_rule_32_a_limit_above_the_ceiling_or_zero_is_refused(tmp_path, value):
    with pytest.raises(SettingsRefusedError) as refused:
        _read(tmp_path, value)
    assert refused.value.problems == (
        f"proposal_size_limit: it's outside what the code allows: from 1 to {MOST_ITEMS}",
    )


@pytest.mark.parametrize("value", ['"40"', "40.0", "true", '"none"'])
def test_rule_32_a_limit_that_cannot_be_read_refuses(tmp_path, value):
    with pytest.raises(SettingsRefusedError) as refused:
        _read(tmp_path, value)
    (problem,) = refused.value.problems
    assert problem.startswith("proposal_size_limit: ")


def test_rule_32_the_ceiling_is_the_most_items_a_proposal_versions_content_can_hold():
    # The shortest entry is a database named by one character, and a comma after it.
    shortest = len(b'["a database","a"],')
    assert MOST_ITEMS == 262_144 // shortest
