"""The proposal texts the reporting module declares: one for each pair of a kind of fact and a kind
of change, with places that name a value and nothing else."""

import pytest

from sds.propose.proposal_texts import DependencyValues, Instead, ProposalText, ProposalTexts
from sds.propose.what_it_may_touch import ItemKind

VALUES = {"library": "fastjson", "version": "2.4.1"}


def may_touch(values):
    return ((ItemKind.FILE_PATH, "pyproject.toml"),)


def text(**changed):
    given = {
        "fact": "test library release",
        "change": "test routine update",
        "restatement": "Update $library to ${version}.",
        "what_would_change": "The pin of $library moves.",
        "what_the_client_sees": "$library at $version, for $$0.",
        "may_touch": may_touch,
    }
    return ProposalText(**(given | changed))


def test_its_texts_are_filled_with_the_values_by_name():
    assert text().filled(VALUES) == {
        "restatement": "Update fastjson to 2.4.1.",
        "what_would_change": "The pin of fastjson moves.",
        "what_the_client_sees": "fastjson at 2.4.1, for $0.",
    }


def test_a_place_with_no_value_raises_key_error():
    with pytest.raises(KeyError):
        text(restatement="Update $library to $release.").filled(VALUES)


@pytest.mark.parametrize(
    "written",
    ["{library.__class__}", "{0.__class__.__mro__}", "{library[0]}", "{}", "{library!r:>10}"],
)
def test_what_str_format_would_read_is_not_reachable_it_stays_text(written):
    """`str.format` is never run on declared text, so an attribute or an index can't be reached."""
    assert text(restatement=f"Update {written}.").filled(VALUES)["restatement"] == (
        f"Update {written}."
    )


@pytest.mark.parametrize(
    "written", ["${library.__class__}", "${library[0]}", "$0", "${}", "a lone $", "${library"]
)
def test_a_place_that_names_more_than_a_value_is_refused_when_declared(written):
    with pytest.raises(ValueError, match="has a place that isn't a name"):
        text(what_would_change=written)


@pytest.mark.parametrize("part", ["restatement", "what_would_change", "what_the_client_sees"])
@pytest.mark.parametrize("wrong", ["", "  ", None, 7])
def test_each_text_is_text_and_not_blank(part, wrong):
    with pytest.raises(ValueError, match="is blank"):
        text(**{part: wrong})


@pytest.mark.parametrize(("fact", "change"), [("", "a change"), ("a fact", " "), (None, "a")])
def test_it_names_its_kind_of_fact_and_kind_of_change(fact, change):
    with pytest.raises(ValueError, match="needs a name"):
        text(fact=fact, change=change)


@pytest.mark.parametrize("wrong", [(), "pyproject.toml"])
def test_it_has_a_function_for_what_it_may_touch(wrong):
    with pytest.raises(ValueError, match="what it may touch"):
        text(may_touch=wrong)


def test_a_pair_declared_twice_is_refused_when_declared():
    with pytest.raises(ValueError, match="is declared twice"):
        ProposalTexts((text(), text(restatement="Another text for the same pair.")))


def test_one_kind_of_fact_may_have_a_text_for_each_kind_of_change_and_the_reverse():
    texts = ProposalTexts((text(), text(change="another change"), text(fact="another fact")))
    assert texts.for_pair("test library release", "another change") == text(change="another change")
    assert texts.for_pair("another fact", "test routine update") == text(fact="another fact")


def test_a_pair_with_no_text_has_none():
    assert ProposalTexts((text(),)).for_pair("test library release", "another change") is None


@pytest.mark.parametrize("wrong", [{"fact": "a fact"}], ids=["a dict"])
def test_only_proposal_texts_are_declared(wrong):
    with pytest.raises(ValueError, match="a proposal text is a dict"):
        ProposalTexts((wrong,))


def test_a_text_names_no_dependency_unless_its_given_names():
    assert text().dependency is None


def test_a_text_names_the_three_values_that_hold_a_dependency():
    names = DependencyValues(name="library", old="from", new="to")
    assert text(dependency=names).dependency == names


@pytest.mark.parametrize(
    "names",
    [
        {"name": "library", "old": "library", "new": "to"},
        {"name": "library", "old": "from", "new": "from"},
        {"name": "to", "old": "from", "new": "to"},
    ],
)
def test_a_declaration_that_names_one_value_twice_is_refused(names):
    with pytest.raises(ValueError, match="names one value twice"):
        DependencyValues(**names)


@pytest.mark.parametrize("which", ["name", "old", "new"])
@pytest.mark.parametrize("value", ["", " ", None, 7])
def test_each_name_in_a_declaration_is_a_name(which, value):
    names = {"name": "library", "old": "from", "new": "to"} | {which: value}
    with pytest.raises(ValueError):
        DependencyValues(**names)


@pytest.mark.parametrize(
    "names", [("library", "from", "to"), "abc", {"name": "library", "old": "from", "new": "to"}]
)
def test_a_text_s_dependency_is_a_declaration_or_none(names):
    with pytest.raises(ValueError, match="dependency"):
        text(dependency=names)


def test_another_text_is_what_the_client_sees_only_for_the_values_its_for():
    instead = Instead(
        when=lambda values: values["version"].startswith("2."),
        what_the_client_sees="$library at $version may change.",
    )
    declared = text(instead=instead)
    assert declared.filled(VALUES)["what_the_client_sees"] == "fastjson at 2.4.1 may change."
    assert declared.filled(VALUES | {"version": "3.0.0"}) == text().filled(
        VALUES | {"version": "3.0.0"}
    )


def test_another_text_is_checked_as_a_proposal_texts_own_are():
    with pytest.raises(ValueError, match="is blank"):
        Instead(when=bool, what_the_client_sees=" ")
    with pytest.raises(ValueError, match="has a place that isn't a name"):
        Instead(when=bool, what_the_client_sees="${library.__class__}")
    with pytest.raises(ValueError, match="a proposal text's other text"):
        text(instead="made up")
