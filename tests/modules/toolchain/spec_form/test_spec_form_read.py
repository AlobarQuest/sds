"""The spec form read, the toolchain module's side: each answer from a stand-in reader."""

import pytest

from sds.modules.toolchain.npm import Refusal, SpecForm
from sds.modules.toolchain.spec_form_read import SpecFormAnswer, SpecFormRead, spec_form_at
from tests.modules.toolchain.conftest import NAME, manifest, with_spec
from tests.modules.toolchain.spec_form.conftest import COMMIT, couldnt_read, holding, not_there


@pytest.mark.parametrize(
    ("spec", "form"),
    [("1.3.0", SpecForm.EXACT), ("^1.3.0", SpecForm.CARET), ("~1.3.0", SpecForm.TILDE)],
)
def test_each_form_is_the_form_answer(spec, form):
    reader = holding(with_spec(spec))
    assert spec_form_at(NAME, COMMIT, reader) == SpecFormAnswer(SpecFormRead.FORM, form=form)
    assert reader.asked_for == [COMMIT]


REFUSING = {
    Refusal.NOT_FOUND: manifest(dependencies={"other": "1.0.0"}),
    Refusal.IN_MORE_THAN_ONE_SECTION: manifest(
        dependencies={NAME: "1.0.0"}, devDependencies={NAME: "1.0.0"}
    ),
    Refusal.ONLY_A_PEER: with_spec("1.0.0", "peerDependencies"),
    Refusal.HAS_WORKSPACES: manifest(workspaces=["a"], dependencies={NAME: "1.0.0"}),
    Refusal.NOT_A_KEPT_FORM: with_spec(">=1.0.0"),
}


def test_every_refusal_but_the_names_is_held():
    # The name is checked before the read, so npm's name refusal is never the read's answer.
    assert set(REFUSING) == set(Refusal) - {Refusal.NAME_NOT_NPMS_FORM}


@pytest.mark.parametrize("refusal", list(REFUSING))
def test_each_refusal_is_the_refused_answer(refusal):
    answer = spec_form_at(NAME, COMMIT, holding(REFUSING[refusal]))
    assert answer == SpecFormAnswer(SpecFormRead.REFUSED, refusal=refusal)


def test_no_manifest_is_the_no_manifest_answer():
    assert spec_form_at(NAME, COMMIT, not_there()) == SpecFormAnswer(SpecFormRead.NO_MANIFEST)


def test_a_read_that_couldnt_check_is_couldnt_check():
    answer = spec_form_at(NAME, COMMIT, couldnt_read())
    assert answer == SpecFormAnswer(SpecFormRead.COULDNT_CHECK)


@pytest.mark.parametrize("text", ["not json", "[]", manifest(dependencies=["x"])])
def test_a_manifest_npm_cant_read_is_couldnt_check(text):
    answer = spec_form_at(NAME, COMMIT, holding(text))
    assert answer == SpecFormAnswer(SpecFormRead.COULDNT_CHECK)


@pytest.mark.parametrize(("name", "commit"), [("not a name", COMMIT), (NAME, "a" * 39)])
def test_a_bad_name_or_commit_is_refused_before_the_read(name, commit):
    reader = holding(with_spec("1.0.0"))
    with pytest.raises(ValueError):
        spec_form_at(name, commit, reader)
    assert reader.asked_for == []


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": SpecFormRead.FORM},
        {"answer": SpecFormRead.FORM, "form": SpecForm.EXACT, "refusal": Refusal.NOT_FOUND},
        {"answer": SpecFormRead.FORM, "form": "^"},
        {"answer": SpecFormRead.REFUSED},
        {"answer": SpecFormRead.REFUSED, "refusal": Refusal.NOT_FOUND.value},
        {"answer": SpecFormRead.NO_MANIFEST, "form": SpecForm.CARET},
        {"answer": SpecFormRead.NO_MANIFEST, "form": "^"},
        {"answer": SpecFormRead.COULDNT_CHECK, "refusal": "refused"},
        {"answer": SpecFormRead.COULDNT_CHECK, "refusal": Refusal.NOT_FOUND},
        {"answer": "form", "form": SpecForm.CARET},
    ],
)
def test_an_answer_holds_only_its_own_field(fields):
    with pytest.raises(ValueError):
        SpecFormAnswer(**fields)
