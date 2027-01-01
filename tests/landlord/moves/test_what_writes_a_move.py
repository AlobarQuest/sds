"""Only the command that moves an app writes a move's record, through one writer, and with exactly
the keys that the last release reads, so that a release can be undone."""

import ast
from pathlib import Path

import pytest

import sds
from tests.landlord.move_app.conftest import moving

__all__ = ["moving"]

SOURCE = Path(sds.__file__).parent
FOLDER = "moves"
MODULE = "<module>"
# What release 5a0f5962 reads of a record and of each of its resources: just these, and no other.
READ = {
    "client",
    "app",
    "state",
    "list_fingerprint",
    "proposal_fingerprint",
    "commit",
    "started_at",
    "changed_at",
    "apps_network",
    "resources",
    "old_containers",
    "before",
}
READ_OF_EACH = {"kind", "name", "uuid", "leaves", "cpu_millicores", "memory_mib"}
# Where the folder of the moves' records may be named: its name, its reader, its writer, and the
# state copy.
MAY_NAME_IT = {
    ("landlord/journal.py", MODULE),
    ("landlord/journal.py", "move_files"),
    ("landlord/journal.py", "write_move"),
    ("landlord/state_files.py", MODULE),
}


def _names_the_folder(node):
    if isinstance(node, ast.Name):
        return node.id == "MOVES"
    # A name or a path with the folder in it, and not a sentence.
    given = node.value if isinstance(node, ast.Constant) else None
    return isinstance(given, str) and " " not in given and FOLDER in given.split("/")


def _naming(node, within=MODULE):
    """Each function under `node`, or the module itself, whose own code names the folder."""
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        within = node.name
    if _names_the_folder(node):
        yield within
    for child in ast.iter_child_nodes(node):
        yield from _naming(child, within)


def _uses(name):
    """Each file of SDS's with code that uses `name`, as a name or as something's own."""
    return {
        str(path.relative_to(SOURCE))
        for path in SOURCE.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text()))
        if (isinstance(node, ast.Attribute) and node.attr == name)
        or (isinstance(node, ast.Name) and node.id == name)
    }


def test_only_the_command_that_moves_an_app_writes_a_moves_record():
    assert _uses("write_move") == {"landlord/move_records.py"}
    assert _uses("MoveRecords") == {"landlord/move_steps.py"}
    assert _uses("MoveSteps") == {
        "landlord/move_app.py",
        "landlord/put_back_app.py",
        # A move to the landlord's build reads these records, and has one of its own.
        "landlord/build_move_checks.py",
        "landlord/build_move_steps.py",
        "landlord/move_build.py",
    }


@pytest.mark.parametrize("act", ["move", "put_back"])
def test_a_record_written_has_just_the_keys_the_last_release_reads(moving, act):
    moving.moved()
    getattr(moving, act)()
    record = moving.record()
    assert set(record) == READ
    assert [set(each) for each in record["resources"]] == [READ_OF_EACH, READ_OF_EACH]
    assert set(record["before"]) == {"pin", "containers", "limits"}


def test_the_folder_of_the_moves_records_is_named_nowhere_else():
    named = {
        (str(path.relative_to(SOURCE)), within)
        for path in SOURCE.rglob("*.py")
        for within in _naming(ast.parse(path.read_text()))
    }
    assert named == MAY_NAME_IT
