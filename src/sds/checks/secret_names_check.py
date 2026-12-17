"""Check that every name the code asks the secret store for is in the secret inventory, and that
every entry in the inventory is used.

An ask is a call of one of the store's ways in by name (`read`, `write`, the four for a rotation's
temporary secret) or of `changed_at`, imported in any scope from where each is declared, or called
on its module. Its name is followed through the module's constants and the constants it imports
from `sds`, or read off a module it imports, to text. A name that its function binds, a parameter
or a local name, isn't followed: the check notes where. A secret the store reads by
name is used when an ask gives its name; one the landlord places is used when a module other than
the inventory imports a constant that is where it's placed. Each module an entry says uses it must
be there. A name that may be a value is never repeated: each secret's shape is replaced by its kind.
"""

import ast
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.secret_shapes import redacted
from sds.checks.tree import text_of
from sds.identity_and_secrets.inventory import INVENTORY, Reached, Secret

SOURCE = Path("src")
STORE = "sds.identity_and_secrets.store"
# Each way in by name, with where its name is among the arguments.
ASKS = {
    (STORE, "read"): 2,
    (STORE, "write"): 2,
    (STORE, "create_temporary"): 3,
    (STORE, "read_temporary"): 3,
    (STORE, "write_temporary"): 3,
    (STORE, "delete_temporary"): 3,
    ("sds.identity_and_secrets.secret_ages", "changed_at"): 2,
}
NAME = "name"
ASKING_MODULES = frozenset(module for module, _ in ASKS)


@dataclass(frozen=True)
class _Module:
    path: Path
    tree: ast.Module
    # What each module-level name is bound to: an expression here, or a name in another module.
    bound: dict[str, ast.expr | tuple[str, str]]


def check_secret_names(root: Path, inventory: tuple[Secret, ...] = INVENTORY) -> Found:
    modules = _modules(root)
    listed = {secret.name for secret in inventory}
    asked: set[str] = set()
    problems: list[str] = []
    unfollowed: Counter[Path] = Counter()
    followed = 0
    for name, module in modules.items():
        for line, argument in _asks(module):
            value = _text(modules, name, argument, set())
            if value is None:
                unfollowed[module.path] += 1
                continue
            followed += 1
            asked.add(value)
            if value not in listed:
                problems.append(
                    f"{module.path}:{line} asks the secret store for {value},"
                    " which the inventory doesn't list"
                )
    imported = _imported(modules, {secret.__module__ for secret in inventory})
    problems += [problem for secret in inventory for problem in _unused(secret, asked, imported)]
    problems += [
        f"{secret.name} is used by {user}, which isn't there"
        for secret in inventory
        for user in secret.used_by
        if user not in modules
    ]
    things = f"asks of the secret store, against {len(inventory)} secrets in the inventory"
    problems = [redacted(problem) for problem in problems]
    return Found(followed, things, tuple(problems), notes=_notes(unfollowed))


def _notes(unfollowed: Counter[Path]) -> tuple[str, ...]:
    if not unfollowed:
        return ()
    where = ", ".join(f"{path} ({count})" for path, count in sorted(unfollowed.items()))
    total = unfollowed.total()
    return (
        f"{total} more take the secret's name from a parameter or a local name, which this check"
        f" doesn't follow: {where}",
    )


def _unused(secret: Secret, asked: set[str], imported: set[str]) -> list[str]:
    if secret.reached is Reached.BY_NAME and secret.name not in asked:
        return [f"{secret.name} is in the inventory, and nothing asks the store for it"]
    places = {str(placed.path) for placed in secret.destinations}
    if secret.reached is Reached.PLACED and not places & imported:
        return [f"{secret.name} is in the inventory, and nothing refers to where it's placed"]
    return []


def _modules(root: Path) -> dict[str, _Module]:
    paths = sorted((root / SOURCE / "sds").rglob("*.py"))
    modules = {}
    for path in paths:
        relative = path.relative_to(root)
        try:
            tree = ast.parse(text_of(root, relative), filename=str(relative))
        except SyntaxError as error:
            raise CouldntCheckError(f"{relative} can't be read: {error.msg}") from error
        parts = relative.relative_to(SOURCE).with_suffix("").parts
        name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
        modules[name] = _Module(relative, tree, _bindings(tree))
    return modules


def _bindings(tree: ast.Module) -> dict[str, ast.expr | tuple[str, str]]:
    bound: dict[str, ast.expr | tuple[str, str]] = {}
    for statement in tree.body:
        if isinstance(statement, ast.ImportFrom) and statement.module and not statement.level:
            for alias in statement.names:
                bound[alias.asname or alias.name] = (statement.module, alias.name)
        elif isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            if isinstance(statement.targets[0], ast.Name):
                bound[statement.targets[0].id] = statement.value
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
            if isinstance(statement.target, ast.Name):
                bound[statement.target.id] = statement.value
    return bound


def _asks(module: _Module) -> Iterator[tuple[int, ast.expr | None]]:
    """Each ask's line and the expression that gives its name, or None when it gives none or the
    name is one its function binds, such as a parameter."""
    functions, modules = _asking_names(module.tree)
    for bound, call in _calls(module.tree, frozenset()):
        position = _position(call.func, functions, modules)
        if position is None:
            continue
        named = [keyword.value for keyword in call.keywords if keyword.arg == NAME]
        given = call.args[position] if len(call.args) > position else next(iter(named), None)
        yield call.lineno, None if isinstance(given, ast.Name) and given.id in bound else given


def _asking_names(tree: ast.Module) -> tuple[dict[str, int], dict[str, str]]:
    """The names, in any scope, that the asking functions and their modules are imported as."""
    functions: dict[str, int] = {}
    modules: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for alias in node.names:
                local = alias.asname or alias.name
                if (node.module, alias.name) in ASKS:
                    functions[local] = ASKS[(node.module, alias.name)]
                if f"{node.module}.{alias.name}" in ASKING_MODULES:
                    modules[local] = f"{node.module}.{alias.name}"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in ASKING_MODULES:
                    modules[alias.asname or alias.name] = alias.name
    return functions, modules


def _position(func: ast.expr, functions: dict[str, int], modules: dict[str, str]) -> int | None:
    if isinstance(func, ast.Name):
        return functions.get(func.id)
    if isinstance(func, ast.Attribute):
        dotted = _dotted(func.value)
        module = modules.get(dotted or "", dotted if dotted in ASKING_MODULES else None)
        return ASKS.get((module or "", func.attr))
    return None


def _dotted(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        outer = _dotted(node.value)
        return f"{outer}.{node.attr}" if outer is not None else None
    return None


def _calls(node: ast.AST, bound: frozenset[str]) -> Iterator[tuple[frozenset[str], ast.Call]]:
    """Each call under `node`, with the names its enclosing functions bind."""
    for child in ast.iter_child_nodes(node):
        inner = bound
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            inner = bound | _bound_in(child)
        elif isinstance(child, ast.Call):
            yield bound, child
        yield from _calls(child, inner)


def _bound_in(function: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> frozenset[str]:
    arguments = function.args
    every = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
    every += [each for each in (arguments.vararg, arguments.kwarg) if each is not None]
    stored = (
        node.id
        for node in ast.walk(function)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    )
    return frozenset({argument.arg for argument in every} | set(stored))


def _text(
    modules: dict[str, _Module], module: str, node: ast.expr | None, seen: set[tuple[str, str]]
) -> str | None:
    """The text `node` is, in `module`: a string, a path built from strings with `Path` and `/`, or
    a module-level name bound to one, here or in another module of `sds`, named alone or read off
    the module. None when it isn't."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return _named(modules, module, node.id, seen)
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        bound = modules[module].bound.get(node.value.id) if module in modules else None
        if isinstance(bound, tuple):
            return _named(modules, ".".join(bound), node.attr, seen)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and len(node.args) == 1:
        if node.func.id == "Path":
            return _text(modules, module, node.args[0], seen)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left = _text(modules, module, node.left, seen)
        right = _text(modules, module, node.right, seen)
        return f"{left}/{right}" if left is not None and right is not None else None
    return None


def _named(
    modules: dict[str, _Module], module: str, name: str, seen: set[tuple[str, str]]
) -> str | None:
    if (module, name) in seen or module not in modules:
        return None
    bound = modules[module].bound.get(name)
    seen = seen | {(module, name)}
    if isinstance(bound, tuple):
        return _named(modules, bound[0], bound[1], seen)
    return _text(modules, module, bound, seen)


def _imported(modules: dict[str, _Module], left_out: set[str]) -> set[str]:
    """The text of each constant a module imports, apart from the modules `left_out`."""
    return {
        text
        for name, module in modules.items()
        if name not in left_out
        for bound in module.bound.values()
        if isinstance(bound, tuple)
        and (text := _named(modules, bound[0], bound[1], set())) is not None
    }
