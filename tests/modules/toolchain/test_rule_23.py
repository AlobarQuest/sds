"""Rule 23, the npm toolchain module's part: a spec can be a URL holding a credential, so no
refusal or reason repeats the spec, the name, or any text from the manifest, and the install
command holds nothing from the member's files."""

import secrets

import pytest

from sds.checks.run_check import CouldntCheckError
from sds.modules.toolchain.npm import Refusal, SpecForm, install_command, spec_form
from sds.propose.dependency import Dependency
from tests.modules.toolchain.conftest import NAME, manifest, with_spec


def _secret_shaped() -> str:
    """A made-up secret, built at run time so no file holds it."""
    return f"zz{secrets.token_hex(20)}"


def _url_spec(secret: str) -> str:
    return f"git+https://made-up-user:{secret}@example.test/made-up.git"


def _texts_of(answer: Refusal) -> tuple[str, str, str]:
    return answer.value, str(answer), repr(answer)


def test_rule_23_a_url_spec_holding_a_secret_never_reaches_the_refusal():
    secret = _secret_shaped()
    spec = _url_spec(secret)
    answer = spec_form(with_spec(spec), NAME)
    assert answer is Refusal.NOT_A_KEPT_FORM
    for text in _texts_of(answer):
        assert secret not in text
        assert "example.test" not in text
        assert NAME not in text


@pytest.mark.parametrize(
    "build",
    [
        lambda secret: manifest(dependencies={NAME: "1.0.0"}, devDependencies={NAME: secret}),
        lambda secret: manifest(peerDependencies={NAME: secret}),
        lambda secret: manifest(workspaces=[secret], dependencies={NAME: "1.0.0"}),
        lambda secret: manifest(dependencies={secret: "1.0.0"}),
    ],
)
def test_rule_23_no_refusal_repeats_text_from_the_manifest(build):
    secret = _secret_shaped()
    answer = spec_form(build(secret), NAME)
    assert type(answer) is Refusal
    for text in _texts_of(answer):
        assert secret not in text
        assert NAME not in text


def test_rule_23_a_refused_name_isnt_repeated():
    secret = _secret_shaped()
    name = f"has space {secret}"
    answer = spec_form(with_spec("1.0.0"), name)
    assert answer is Refusal.NAME_NOT_NPMS_FORM
    assert all(secret not in text for text in _texts_of(answer))
    with pytest.raises(ValueError) as raised:
        install_command(Dependency(name=name, old="1.0.0", new="2.0.0"), SpecForm.EXACT)
    assert secret not in str(raised.value)


@pytest.mark.parametrize(
    "build",
    [
        lambda secret: f'{{"dependencies": {{"{secret}": ',
        lambda secret: f'["{secret}"]',
        lambda secret: manifest(dependencies={NAME: ["1.0.0", secret]}),
        lambda secret: manifest(devDependencies=[secret]),
        lambda secret: f'{{"{secret}": 1, "{secret}": 2}}',
    ],
)
def test_rule_23_no_couldnt_check_reason_repeats_text_from_the_manifest(build):
    secret = _secret_shaped()
    with pytest.raises(CouldntCheckError) as raised:
        spec_form(build(secret), NAME)
    assert secret not in str(raised.value)
    assert NAME not in str(raised.value)
    assert raised.value.__cause__ is None
    assert raised.value.__context__ is None


@pytest.mark.parametrize("form", list(SpecForm))
def test_rule_23_the_command_holds_only_the_approved_name_and_version_and_fixed_flags(form):
    secret = _secret_shaped()
    spec_form(with_spec(_url_spec(secret)), NAME)
    command = install_command(Dependency(name=NAME, old="1.0.0", new="1.1.0"), form)
    assert all(secret not in argument for argument in command)
    assert [argument for argument in command if "@" in argument] == ["left-pad@1.1.0"]
