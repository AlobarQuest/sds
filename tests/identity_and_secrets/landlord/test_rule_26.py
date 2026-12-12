"""Rule 26, the landlord caller's part: only the secret store module holds the landlord credential.

No file in `src/sds` outside `identity_and_secrets/` names the placed credential's source, so no
other part can read it. Another part may hold a built caller and ask it for a GitHub token, and
gets back only the answer: neither the caller nor its answer offers a public attribute or method
that gives the credential's value.
"""

import ast
from pathlib import Path

import sds
from sds.identity_and_secrets.landlord import GitHubToken, GitHubTokenAnswer, LandlordCaller
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL

SOURCE = Path(sds.__file__ or "").parent
HOME = "identity_and_secrets"
SOURCE_NAME = "PlacedCredential"


def names_the_source(path: Path) -> bool:
    """Whether `path` imports, names, or reaches through a module the placed credential's source."""
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and any(a.name == SOURCE_NAME for a in node.names):
            return True
        if isinstance(node, ast.Attribute) and node.attr == SOURCE_NAME:
            return True
        if isinstance(node, ast.Name) and node.id == SOURCE_NAME:
            return True
    return False


def test_rule_26_no_part_outside_identity_and_secrets_names_the_placed_credential():
    naming = [
        path.relative_to(SOURCE).as_posix()
        for path in SOURCE.rglob("*.py")
        if names_the_source(path)
    ]
    assert naming
    assert all(name.startswith(f"{HOME}/") for name in naming), naming


def test_rule_26_the_scan_finds_an_import_or_a_reach_through_a_module(tmp_path):
    imported = tmp_path / "imported.py"
    imported.write_text(f"from sds.identity_and_secrets.landlord import {SOURCE_NAME} as p\n")
    reached = tmp_path / "reached.py"
    reached.write_text(f"import sds.identity_and_secrets.landlord as l\nl.{SOURCE_NAME}\n")
    unrelated = tmp_path / "unrelated.py"
    unrelated.write_text("from sds.identity_and_secrets.landlord import LandlordCaller\n")
    assert names_the_source(imported) is True
    assert names_the_source(reached) is True
    assert names_the_source(unrelated) is False


def test_rule_26_the_caller_offers_only_the_ask(caller):
    public = [name for name in dir(caller) if not name.startswith("_")]
    assert public == [
        "close_network",
        "deploy",
        "github_token",
        "read_out",
        "remove_launch",
        "run_in_launch",
        "set_variable",
        "start_launch",
    ]
    assert [name for name in dir(LandlordCaller) if not name.startswith("_")] == [
        "close_network",
        "deploy",
        "github_token",
        "read_out",
        "remove_launch",
        "run_in_launch",
        "set_variable",
        "start_launch",
    ]


def test_rule_26_an_answer_offers_nothing_that_gives_the_credential(ask):
    answer = ask()
    assert answer.answer is GitHubToken.A_TOKEN
    public = {name for name in dir(answer) if not name.startswith("_")}
    assert public == {"answer", "token", "repository", "expires_at", "refusal", "reason"}
    for name in public:
        held = getattr(answer, name)
        assert CREDENTIAL not in repr(held)
        if isinstance(held, SecretValue):
            assert held.reveal() != CREDENTIAL
    assert set(GitHubTokenAnswer.__dataclass_fields__) == public
