import pytest

from sds.members_and_directives.directives import Directive


def test_a_directive_for_a_kind_not_declared_is_refused_by_name(member, kinds):
    with pytest.raises(ValueError, match="no kind of change named 'test deploy' is declared"):
        Directive(member, "test deploy", kinds)


@pytest.mark.parametrize("member", ["app-a", None])
def test_a_directive_is_for_a_member(kinds, member):
    with pytest.raises(ValueError, match="member"):
        Directive(member, "test restart", kinds)
