"""Rule 20: the instance's start read checks its settings. A bad one refuses, and is named."""

import uuid

import pytest

from sds.instance.run_settings import MODEL_INPUT_PRICE, MODEL_NAME, MODEL_SECRET, MODEL_WAY
from sds.modules.bitwarden.settings import CLIENT_PROJECT, ORGANIZATION, SDS_PROJECT
from sds.propose.size_limit import SIZE_LIMIT


def test_rule_20_a_missing_setting_refuses_and_is_named(refused):
    assert refused(**{SDS_PROJECT.name: None}) == (f"{SDS_PROJECT.name}: it's missing",)


def test_rule_20_a_size_limit_of_zero_refuses_and_is_named(refused):
    (problem,) = refused(**{SIZE_LIMIT.name: "0"})
    assert problem.startswith(f"{SIZE_LIMIT.name}: ")


def test_rule_20_an_uppercase_bitwarden_id_refuses_and_is_named(refused):
    made_up = str(uuid.uuid4()).upper()
    (problem,) = refused(**{ORGANIZATION.name: f'"{made_up}"'})
    assert problem.startswith(f"{ORGANIZATION.name}: ")
    assert made_up not in problem


def test_rule_20_an_undeclared_name_refuses_and_is_named(refused):
    assert refused(made_up_extra="1") == ("made_up_extra: nothing declares it",)


def test_rule_20_a_bad_setting_stops_the_cross_setting_checks(refused):
    project = f'"{uuid.uuid4()}"'
    problems = refused(
        **{SIZE_LIMIT.name: "0", SDS_PROJECT.name: project, CLIENT_PROJECT.name: project}
    )
    assert len(problems) == 1
    assert problems[0].startswith(f"{SIZE_LIMIT.name}: ")


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        (MODEL_WAY, '["a_vendor_not_offered"]'),
        (MODEL_WAY, "[]"),
        (MODEL_WAY, '["client_key", "wardens_subscription"]'),
        (MODEL_NAME, '"claude sonnet"'),
        (MODEL_INPUT_PRICE, "0"),
        (MODEL_SECRET, '"not-an-id"'),
    ],
)
def test_rule_20_a_bad_model_setting_refuses_and_is_named(refused, setting, value):
    (problem,) = refused(**{setting.name: value})
    assert problem.startswith(f"{setting.name}: ")
