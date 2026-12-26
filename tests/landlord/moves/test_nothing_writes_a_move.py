"""No code in SDS writes a move's record yet: this release reads one, so that the next, which writes
it, can be undone. The change that writes one removes this file."""

import ast
from pathlib import Path

import sds

SOURCE = Path(sds.__file__).parent
FOLDER = "moves"
MODULE = "<module>"
# Where the folder of the moves' records may be named: its name, its one reader, and the state copy.
MAY_NAME_IT = {
    ("landlord/journal.py", MODULE),
    ("landlord/journal.py", "move_files"),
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


def test_no_code_writes_a_moves_record():
    named = {
        (str(path.relative_to(SOURCE)), within)
        for path in SOURCE.rglob("*.py")
        for within in _naming(ast.parse(path.read_text()))
    }
    assert named == MAY_NAME_IT
