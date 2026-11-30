import pytest

from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.members_and_directives.features import Feature, Service


def test_a_name_is_declared_once():
    with pytest.raises(ValueError, match="test restart"):
        Declared("kind of change", [KindOfChange("test restart"), KindOfChange("test restart")])


def test_a_feature_name_is_declared_once_whatever_its_service():
    run = Feature("test backup", Service.RUN, mandatory=False)
    update = Feature("test backup", Service.UPDATE, mandatory=True)
    with pytest.raises(ValueError, match="feature 'test backup' is declared twice"):
        Declared("feature", [run, update])


def test_a_declared_name_is_found(kinds, restart):
    assert kinds.named("test restart") == restart


@pytest.mark.parametrize("name", [["test restart"], None])
def test_what_is_not_a_name_is_refused(kinds, name):
    with pytest.raises(ValueError, match="no kind of change named"):
        kinds.named(name)


def test_a_name_not_declared_is_refused_by_name(kinds):
    with pytest.raises(ValueError, match="no kind of change named 'test deploy' is declared"):
        kinds.named("test deploy")


def test_what_is_declared_is_listed_in_order(kinds):
    assert [kind.name for kind in kinds] == ["test routine update", "test restart"]


@pytest.mark.parametrize("name", ["", " ", None])
def test_a_kind_of_change_has_a_name(name):
    with pytest.raises(ValueError, match="name"):
        KindOfChange(name)
