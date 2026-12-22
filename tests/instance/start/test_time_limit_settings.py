"""The time limits on Bitwarden and the record are read and checked at the instance's start (rule
20): each is named when it's refused, and each can only narrow (rule 32)."""

import pytest

from sds.instance import instance_secrets, outside
from sds.instance.instance_secrets import sdk_for
from sds.instance.outside_settings import RECORD_CONNECT_TIME_LIMIT, RECORD_STATEMENT_TIME_LIMIT
from sds.instance.settings import SettingsRefusedError
from sds.modules.bitwarden.sdk import DEFAULT_TIME_LIMIT
from sds.modules.bitwarden.settings import TIME_LIMIT
from sds.record.engine import DEFAULT_CONNECT_LIMIT, DEFAULT_STATEMENT_LIMIT


def test_each_default_is_a_value_its_setting_allows():
    assert TIME_LIMIT.allows(DEFAULT_TIME_LIMIT)
    assert RECORD_CONNECT_TIME_LIMIT.allows(DEFAULT_CONNECT_LIMIT)
    assert RECORD_STATEMENT_TIME_LIMIT.allows(DEFAULT_STATEMENT_LIMIT)


@pytest.mark.parametrize("value", ["0", "100000", None])
@pytest.mark.parametrize(
    "setting", [TIME_LIMIT, RECORD_CONNECT_TIME_LIMIT, RECORD_STATEMENT_TIME_LIMIT]
)
def test_a_bad_or_missing_limit_refuses_the_start_naming_the_setting(read, setting, value):
    with pytest.raises(SettingsRefusedError) as refused:
        read(**{setting.name: value})

    assert [problem.split(":")[0] for problem in refused.value.problems] == [setting.name]


def test_the_records_limits_are_what_its_connection_is_opened_with(read, monkeypatch):
    opened = []
    real = outside.open_engine

    def keeping(address, **limits):
        opened.append(limits)
        return real(address, **limits)

    monkeypatch.setattr(outside, "open_engine", keeping)
    settings = read(record_connect_time_limit="7", record_statement_time_limit="9")
    outside.record_engine(settings, "made_up_role", lambda _: None)
    assert opened == [{"connect_limit": 7, "statement_limit": 9}]


def test_bitwardens_limit_is_what_the_instances_sdk_is_built_with(read, monkeypatch):
    built = []
    monkeypatch.setattr(
        instance_secrets, "real_sdk", lambda *address, time_limit: built.append(time_limit)
    )
    sdk_for(read(bitwarden_time_limit="12"))("https://api.example", "https://identity.example")
    assert built == [12]
