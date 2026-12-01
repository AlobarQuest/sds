import pytest

from sds.members_and_directives.people import Client, Member, Portfolio


@pytest.mark.parametrize("name", ["", "  ", None, 1])
def test_a_client_has_a_name(name):
    with pytest.raises(ValueError, match="name"):
        Client(name, "a login")


@pytest.mark.parametrize("identification", ["", " ", None, ("a login", "a key")])
def test_a_client_has_one_identification_method(identification):
    with pytest.raises(ValueError, match="identification"):
        Client("Client A", identification)


@pytest.mark.parametrize("name", ["", " ", None])
def test_a_member_has_a_name(client, name):
    with pytest.raises(ValueError, match="name"):
        Member(name, client)


@pytest.mark.parametrize("owner", ["Client A", None])
def test_a_member_belongs_to_a_client(owner):
    with pytest.raises(ValueError, match="client"):
        Member("app-a", owner)


@pytest.mark.parametrize("owner", ["Client A", None])
def test_a_portfolio_belongs_to_a_client(member, owner):
    with pytest.raises(ValueError, match="client"):
        Portfolio(owner, [member])


@pytest.mark.parametrize("item", ["app-a", None, ["app-a"]])
def test_a_portfolio_holds_only_members(client, item):
    with pytest.raises(ValueError, match="member"):
        Portfolio(client, [item])


def test_a_portfolio_can_be_empty(client):
    assert Portfolio(client, []).members == frozenset()


def test_a_member_is_one_member_however_often_it_is_given(client, member):
    assert Portfolio(client, [member, Member("app-a", client)]).members == frozenset({member})


def test_two_clients_members_of_one_name_are_two_members(member, other_client):
    assert member != Member("app-a", other_client)
