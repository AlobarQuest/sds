"""The npm toolchain module: which form a dependency's spec has, and the one command that updates
it."""

from typing import Any

import pytest

from sds.identity_and_secrets.landlord_launch_run import checked_command
from sds.modules.github.reader import LOCK_FILE
from sds.modules.toolchain.npm import LOCK_ONLY, Refusal, SpecForm, install_command, spec_form
from sds.propose.dependency import Dependency
from tests.modules.toolchain.conftest import NAME, PEER, SCOPED, SECTIONS, manifest, with_spec

FORMS = [("1.2.3", SpecForm.EXACT), ("^1.2.3", SpecForm.CARET), ("~1.2.3", SpecForm.TILDE)]
NOT_A_FORM: Any = "exact"
COMMON = ("--ignore-scripts", LOCK_ONLY, "--no-audit", "--no-fund")


@pytest.mark.parametrize("section", SECTIONS)
@pytest.mark.parametrize(("spec", "form"), FORMS)
def test_each_form_is_found_in_each_section(section, spec, form):
    assert spec_form(with_spec(spec, section), NAME) is form


@pytest.mark.parametrize(
    ("spec", "form"),
    [
        ("^1.2.3-beta.1", SpecForm.CARET),
        ("~1.2.3-rc.0+build.7", SpecForm.TILDE),
        ("^1.2.3+sha.5114f85", SpecForm.CARET),
        ("1.0.0-alpha", SpecForm.EXACT),
    ],
)
def test_a_pre_release_and_a_build_part_keep_the_form(spec, form):
    assert spec_form(with_spec(spec), NAME) is form


def test_a_scoped_name_is_found():
    assert spec_form(with_spec("^2.0.0", name=SCOPED), SCOPED) is SpecForm.CARET


def test_other_dependencies_in_the_same_section_are_ignored():
    text = manifest(dependencies={"other": "latest", NAME: "~1.0.0"}, devDependencies={"x": "*"})
    assert spec_form(text, NAME) is SpecForm.TILDE


def test_not_found_is_refused():
    assert spec_form(with_spec("1.0.0", name="other"), NAME) is Refusal.NOT_FOUND
    assert spec_form(manifest(), NAME) is Refusal.NOT_FOUND


@pytest.mark.parametrize(
    "sections",
    [
        {"dependencies": "1.0.0", "devDependencies": "1.0.0"},
        {"devDependencies": "1.0.0", "optionalDependencies": "^1.0.0"},
        {"dependencies": "1.0.0", PEER: "^1.0.0"},
    ],
)
def test_a_dependency_in_two_sections_is_refused(sections):
    text = manifest(**{section: {NAME: spec} for section, spec in sections.items()})
    assert spec_form(text, NAME) is Refusal.IN_MORE_THAN_ONE_SECTION


def test_a_dependency_only_in_peer_dependencies_is_refused():
    assert spec_form(with_spec("^1.0.0", PEER), NAME) is Refusal.ONLY_A_PEER


@pytest.mark.parametrize("workspaces", [["apps/*"], {"apps": ["a"]}, []])
def test_a_manifest_with_workspaces_is_refused(workspaces):
    text = manifest(workspaces=workspaces, dependencies={NAME: "1.0.0"})
    assert spec_form(text, NAME) is Refusal.HAS_WORKSPACES


@pytest.mark.parametrize(
    "spec",
    [
        ">=1.0.0",
        "1.x",
        "1.0.0 - 2.0.0",
        "latest",
        "git+https://example.test/made-up.git",
        "file:../x",
        "workspace:*",
        "^^1.0.0",
        "~~1.0.0",
        "^~1.0.0",
        "^1.2",
        "1.2",
        "=1.0.0",
        "v1.0.0",
        " 1.0.0",
        "1.0.0 ",
        "*",
        "",
        "npm:other@1.0.0",
        "01.0.0",
    ],
)
def test_a_spec_that_isnt_a_full_version_alone_or_after_one_prefix_is_refused(spec):
    assert spec_form(with_spec(spec), NAME) is Refusal.NOT_A_KEPT_FORM


@pytest.mark.parametrize("name", ["", "Has Space", "../escape", "a/b", "@scope", None, 7])
def test_a_name_npm_refuses_is_refused(name):
    assert spec_form(with_spec("1.0.0"), name) is Refusal.NAME_NOT_NPMS_FORM


def test_the_lock_only_flag_is_named_from_npms_lock_file():
    """The flag's text is checked against npm's lock file name, from its one home."""
    assert LOCK_ONLY == f"--{LOCK_FILE.removesuffix('.json')}-only"


@pytest.mark.parametrize(
    ("form", "flags"),
    [
        (SpecForm.EXACT, ("--save-exact=true",)),
        (SpecForm.CARET, ("--save-exact=false", "--save-prefix=^")),
        (SpecForm.TILDE, ("--save-exact=false", "--save-prefix=~")),
    ],
)
def test_install_command_for_each_form_exactly(form, flags):
    dependency = Dependency(name=NAME, old="1.0.0", new="1.4.2-rc.1")
    assert install_command(dependency, form) == (
        "npm",
        "install",
        "left-pad@1.4.2-rc.1",
        *COMMON,
        *flags,
    )


def test_install_command_for_a_scoped_name():
    command = install_command(Dependency(name=SCOPED, old="1.0.0", new="2.0.0"), SpecForm.CARET)
    assert command[2] == "@scope/pkg@2.0.0"


@pytest.mark.parametrize("name", ["Has Space", "../escape", "a/b", "@scope", "x" * 215])
def test_install_command_refuses_a_name_npm_refuses(name):
    with pytest.raises(ValueError, match="npm's form"):
        install_command(Dependency(name=name, old="1.0.0", new="2.0.0"), SpecForm.EXACT)


def test_install_command_refuses_what_isnt_a_form():
    with pytest.raises(ValueError, match="form"):
        install_command(Dependency(name=NAME, old="1.0.0", new="2.0.0"), NOT_A_FORM)


@pytest.mark.parametrize("form", list(SpecForm))
def test_install_command_is_one_the_launch_contract_takes(form):
    command = install_command(Dependency(name=SCOPED, old="1.0.0", new="2.0.0"), form)
    assert checked_command(command) == command
