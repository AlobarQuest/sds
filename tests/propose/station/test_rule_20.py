"""Rule 20 at Propose's draft station: an instance doesn't start without the draft's tries, and its
start names it."""

import pytest

from sds.instance.declarations import Declarations
from sds.instance.settings import SettingsRefusedError, read_settings
from sds.instance.the_instances_settings import THE_INSTANCES_SETTINGS
from sds.propose.draft_tries import DRAFT_TRIES


def test_rule_20_the_instances_start_reads_the_draft_tries():
    assert DRAFT_TRIES in THE_INSTANCES_SETTINGS


@pytest.mark.parametrize(("line", "problem"), [("", "it's missing"), ("= 4", None)])
def test_rule_20_a_missing_or_bad_value_is_refused_by_its_name(tmp_path, line, problem):
    path = tmp_path / "configuration.toml"
    path.write_text(f"{DRAFT_TRIES.name} {line}\n" if line else "")
    with pytest.raises(SettingsRefusedError) as refused:
        read_settings(path, Declarations([DRAFT_TRIES]))
    [said] = refused.value.problems
    assert said.startswith(f"{DRAFT_TRIES.name}: ")
    if problem is not None:
        assert said == f"{DRAFT_TRIES.name}: {problem}"
