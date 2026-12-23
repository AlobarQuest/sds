import dataclasses

import pytest

from sds.instance.declarations import Declarations
from sds.instance.kinds import DeclarationRefusedError, SecretName, Switch, WholeNumber


def switch(name="restarts", meaning="Whether it restarts."):
    return Switch(name=name, meaning=meaning)


def test_a_second_declaration_of_a_name_is_refused_by_name():
    with pytest.raises(DeclarationRefusedError) as refusal:
        Declarations([switch(), switch("other"), switch(meaning="Something else.")])
    assert str(refusal.value) == "restarts: it's declared more than once"


def test_the_same_declaration_twice_is_refused():
    with pytest.raises(DeclarationRefusedError, match="restarts"):
        Declarations([switch()] * 2)


def test_every_name_that_is_declared_twice_is_in_one_answer():
    with pytest.raises(DeclarationRefusedError, match="a: .*; b: "):
        Declarations([switch("a"), switch("b"), switch("b"), switch("a")])


@pytest.mark.parametrize("name", ["", " ", "Limit", "a b", "a-b", "a.b", "_a", "a1", None, "a\n"])
def test_a_name_in_another_form_is_refused(name):
    with pytest.raises(DeclarationRefusedError):
        switch(name)


def test_a_name_of_sixty_letters_is_the_longest():
    assert switch("a" * 60).name == "a" * 60
    with pytest.raises(DeclarationRefusedError):
        switch("a" * 61)


@pytest.mark.parametrize("meaning", ["", " ", None])
def test_a_declaration_without_a_meaning_is_refused(meaning):
    with pytest.raises(DeclarationRefusedError, match="restarts"):
        switch(meaning=meaning)


@pytest.mark.parametrize("default", [0, 6, True, "3"])
def test_a_default_the_setting_doesnt_allow_is_refused(default):
    limits = {"lowest": 1, "highest": 5, "zero_allowed": False}
    with pytest.raises(DeclarationRefusedError, match="limit: its default"):
        WholeNumber(name="limit", meaning="How many.", **limits, default=default)


def test_a_declaration_cannot_be_changed():
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(switch(), "name", "other")


def test_what_is_declared_is_a_copy():
    declared = [switch()]
    declarations = Declarations(declared)
    declared.append(switch("other"))
    assert declarations.names == {"restarts"}


@pytest.mark.parametrize("allowed", ["ab1", "0.a", "A", "a b", ""])
def test_a_secrets_name_is_in_the_form_of_a_name(allowed):
    with pytest.raises(DeclarationRefusedError, match="login"):
        SecretName(name="login", meaning="Which.", allowed=frozenset({allowed}))
