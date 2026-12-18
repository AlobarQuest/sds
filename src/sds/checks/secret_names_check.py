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


type Function = ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda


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
    unfollowed: list[str] = []
    followed = 0
    for name, module in modules.items():
        for line, values in _asks(modules, name):
            if values is None:
                unfollowed.append(
                    f"{module.path}:{line} takes the secret's name from a parameter or a local"
                    " name that no guard holds to a list, which this check can't follow"
                )
                continue
            followed += 1
            asked.update(values)
            problems += [
                f"{module.path}:{line} asks the secret store for {value},"
                " which the inventory doesn't list"
                for value in values
                if value not in listed
            ]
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
    return Found(followed, things, tuple(problems), tuple(unfollowed))


def _unused(secret: Secret, asked: set[str], imported: set[str]) -> list[str]:
    if secret.reached in (Reached.BY_NAME, Reached.TEMPORARY) and secret.name not in asked:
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


def _asks(modules: dict[str, _Module], name: str) -> Iterator[tuple[int, tuple[str, ...] | None]]:
    """Each ask's line and the texts its name can be, or None when they can't be followed."""
    module = modules[name]
    functions, asking = _asking_names(module.tree)
    for function, bound, call in _calls(module.tree, None, frozenset()):
        position = _position(call.func, functions, asking)
        if position is None:
            continue
        named = [keyword.value for keyword in call.keywords if keyword.arg == NAME]
        given = call.args[position] if len(call.args) > position else next(iter(named), None)
        if isinstance(given, ast.Name) and given.id in bound:
            yield call.lineno, _guarded(modules, name, function, given.id)
        else:
            text = _text(modules, name, given, set())
            yield call.lineno, None if text is None else (text,)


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


def _calls(
    node: ast.AST, function: Function | None, bound: frozenset[str]
) -> Iterator[tuple[Function | None, frozenset[str], ast.Call]]:
    """Each call under `node`, with its innermost function and the names its functions bind."""
    for child in ast.iter_child_nodes(node):
        inner, names = function, bound
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            inner, names = child, bound | _bound_in(child)
        elif isinstance(child, ast.Call):
            yield function, bound, child
        yield from _calls(child, inner, names)


def _guarded(
    modules: dict[str, _Module], module: str, function: Function | None, name: str
) -> tuple[str, ...] | None:
    """The texts a guard at the start of `function` holds its parameter `name` to, or None."""
    if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return None
    if name not in _parameters(function) or name in _stored(function):
        return None
    first = next(iter(_statements(function)), None)
    listed = _guard(first, name)
    if listed is not None:
        return _texts(modules, module, listed, set())
    if not isinstance(first, ast.Expr) or not isinstance(first.value, ast.Call):
        return None
    call = first.value
    if call.keywords or len(call.args) != 1 or not isinstance(call.args[0], ast.Name):
        return None
    if call.args[0].id != name or not isinstance(call.func, ast.Name):
        return None
    found = _function(modules, module, call.func.id, set())
    if found is None:
        return None
    where, guard = found
    parameters = _parameters(guard)
    statements = _statements(guard)
    if len(parameters) != 1 or len(statements) != 1:
        return None
    listed = _guard(statements[0], parameters[0])
    return None if listed is None else _texts(modules, where, listed, set())


def _guard(statement: ast.stmt | None, name: str) -> ast.expr | None:
    """The list in `if <name> not in <list>: raise ...`, when `statement` is that."""
    if not isinstance(statement, ast.If) or statement.orelse or len(statement.body) != 1:
        return None
    test = statement.test
    if not isinstance(statement.body[0], ast.Raise) or not isinstance(test, ast.Compare):
        return None
    if not isinstance(test.left, ast.Name) or test.left.id != name:
        return None
    if len(test.ops) != 1 or not isinstance(test.ops[0], ast.NotIn):
        return None
    return test.comparators[0]


def _function(
    modules: dict[str, _Module], module: str, name: str, seen: set[tuple[str, str]]
) -> tuple[str, ast.FunctionDef | ast.AsyncFunctionDef] | None:
    """The module-level function `name` is in `module`, followed through imports, with its
    module."""
    if (module, name) in seen or module not in modules:
        return None
    for statement in modules[module].tree.body:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if statement.name == name:
                return module, statement
    bound = modules[module].bound.get(name)
    if isinstance(bound, tuple):
        return _function(modules, bound[0], bound[1], seen | {(module, name)})
    return None


def _texts(
    modules: dict[str, _Module], module: str, node: ast.expr, seen: set[tuple[str, str]]
) -> tuple[str, ...] | None:
    """The texts a list is: a dict's keys, or a tuple's, list's, or set's items, each followed as
    `_text` follows it, through module-level names. None when any can't be followed."""
    if isinstance(node, ast.Name):
        if (module, node.id) in seen or module not in modules:
            return None
        bound = modules[module].bound.get(node.id)
        seen = seen | {(module, node.id)}
        if isinstance(bound, tuple):
            return _texts(modules, bound[0], ast.Name(bound[1]), seen)
        return None if bound is None else _texts(modules, module, bound, seen)
    items: list[ast.expr | None]
    if isinstance(node, ast.Dict):
        items = list(node.keys)
    elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        items = list(node.elts)
    else:
        return None
    texts = [_text(modules, module, item, set()) for item in items]
    if not texts or any(text is None for text in texts):
        return None
    return tuple(text for text in texts if text is not None)


def _parameters(function: Function) -> list[str]:
    arguments = function.args
    every = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
    every += [each for each in (arguments.vararg, arguments.kwarg) if each is not None]
    return [argument.arg for argument in every]


def _stored(function: Function) -> set[str]:
    return {
        node.id
        for node in ast.walk(function)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    }


def _statements(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.stmt]:
    """The function's body, without its docstring."""
    body = function.body
    first = body[0] if body else None
    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
        return body[1:] if isinstance(first.value.value, str) else body
    return body


def _bound_in(function: Function) -> frozenset[str]:
    return frozenset(_parameters(function)) | _stored(function)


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
