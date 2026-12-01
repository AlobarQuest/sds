import pytest

from sds.members_and_directives.features import Feature, Service


def test_there_are_three_services():
    assert [service.value for service in Service] == ["Run", "Update", "Change"]


@pytest.mark.parametrize("service", ["Run", None])
def test_a_feature_belongs_to_one_service(service):
    with pytest.raises(ValueError, match="service"):
        Feature("test alerting", service, mandatory=True)


@pytest.mark.parametrize("mandatory", [None, 1, "yes"])
def test_a_feature_is_mandatory_or_optional(mandatory):
    with pytest.raises(ValueError, match="mandatory"):
        Feature("test alerting", Service.RUN, mandatory=mandatory)


@pytest.mark.parametrize("name", ["", " ", None])
def test_a_feature_has_a_name(name):
    with pytest.raises(ValueError, match="name"):
        Feature(name, Service.RUN, mandatory=True)
