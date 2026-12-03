"""Rule 20 at Propose: an instance doesn't start without the size limit, and names it."""

import pytest

from sds.instance.declarations import Declarations
from sds.instance.settings import SettingsRefusedError, read_settings
from sds.propose.size_limit import SIZE_LIMIT


def test_rule_20_a_missing_size_limit_is_refused_by_its_name(tmp_path):
    path = tmp_path / "configuration.toml"
    path.write_text("")
    with pytest.raises(SettingsRefusedError) as refused:
        read_settings(path, Declarations([SIZE_LIMIT]))
    assert refused.value.problems == ("proposal_size_limit: it's missing",)
