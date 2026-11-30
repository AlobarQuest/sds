import pytest

from sds.members_and_directives.grants import Grant


def test_a_grant_is_a_ticket_to_an_optional_feature(member, features):
    grant = Grant(member, "test uptime report", features)
    assert (grant.member, grant.feature) == (member, features.named("test uptime report"))


def test_a_grant_for_a_mandatory_feature_is_refused_by_name(member, features):
    with pytest.raises(ValueError, match="'test alerting' is mandatory"):
        Grant(member, "test alerting", features)


def test_a_grant_for_a_feature_not_declared_is_refused_by_name(member, features):
    with pytest.raises(ValueError, match="no feature named 'test backups' is declared"):
        Grant(member, "test backups", features)


@pytest.mark.parametrize("member", ["app-a", None])
def test_a_grant_is_for_a_member(features, member):
    with pytest.raises(ValueError, match="member"):
        Grant(member, "test uptime report", features)
