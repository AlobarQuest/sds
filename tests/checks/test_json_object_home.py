"""The strict JSON object read has one home: none of the sites that read one with it keeps its own
copy of the guards (build quality 1)."""

import ast
from pathlib import Path

import pytest

import sds

SRC = Path(sds.__file__).parent
HOME = SRC / "checks" / "json_object.py"
SITES = (
    "change_manager/caller.py",
    "change_manager/sign_in.py",
    "identity_and_secrets/deploy_call.py",
    "identity_and_secrets/landlord.py",
    "identity_and_secrets/landlord_deploy.py",
    "identity_and_secrets/landlord_replies.py",
    "modules/running_commit/replies.py",
    "propose/draft.py",
    "modules/github/_call_json.py",
    "modules/alert_hub/replies.py",
    "modules/github/replies.py",
    "modules/github/writer.py",
    "identity_and_secrets/published_keys.py",
    "modules/bitwarden/replies.py",
    "instance/web/arriving.py",
)
GUARDS = ("object_pairs_hook", "parse_constant")


def _guards_in(path: Path) -> list[str]:
    tree = ast.parse(path.read_text())
    return [
        keyword.arg
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        for keyword in node.keywords
        if keyword.arg in GUARDS
    ]


@pytest.mark.parametrize("site", SITES)
def test_a_site_keeps_no_copy_of_the_guards(site):
    assert _guards_in(SRC / site) == []


def test_the_home_holds_both_guards():
    assert sorted(_guards_in(HOME)) == sorted(GUARDS)


def test_change_managers_own_copy_is_gone():
    assert not (SRC / "change_manager" / "json_object.py").exists()
