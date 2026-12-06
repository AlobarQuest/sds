"""Rule 23, the Bitwarden adapter's settings: a refusal names the settings, never their values."""

import uuid

import pytest

from sds.instance.settings import SettingsRefusedError
from sds.modules.bitwarden.settings import check_the_projects_differ


def test_rule_23_equal_projects_refuse_without_the_value(read_bitwarden_settings):
    project = str(uuid.uuid4())
    settings = read_bitwarden_settings(
        bitwarden_sds_project=project, bitwarden_client_project=project
    )
    with pytest.raises(SettingsRefusedError) as refusal:
        check_the_projects_differ(settings)
    said = [str(refusal.value), *refusal.value.problems]
    assert len(said) == 2
    assert all(project not in text for text in said)


@pytest.mark.parametrize(
    "name", ["bitwarden_organization", "bitwarden_sds_project", "bitwarden_client_project"]
)
@pytest.mark.parametrize("form", [str.upper, lambda text: f"{{{text}}}", lambda text: f"{text} "])
def test_rule_23_a_bad_id_refuses_naming_the_setting_without_the_value(
    read_bitwarden_settings, name, form
):
    made_up = str(uuid.uuid4())
    with pytest.raises(SettingsRefusedError) as refusal:
        read_bitwarden_settings(**{name: form(made_up)})
    (problem,) = refusal.value.problems
    assert problem.startswith(f"{name}: ")
    for text in (str(refusal.value), problem):
        assert made_up not in text
        assert made_up.upper() not in text
