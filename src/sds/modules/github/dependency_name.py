"""An npm dependency's name, checked before it's used in a path or an ask (rule 30)."""

import re
from typing import Final

# npm's rules for a name (npm Docs, "Configuring npm", the manifest's `name` field): at most 214
# characters, its scope included; only URL-safe characters; and only a scoped name may begin with a
# dot or an underscore. Capitals are allowed, since npm refuses them only in new names. No part is
# `.` or `..`, and a name holds no slash but its scope's, so it names only a direct dependency.
DEPENDENCY_NAME: Final = re.compile(
    r"@[A-Za-z0-9~-][A-Za-z0-9._~-]*/(?!\.\.?$)[A-Za-z0-9._~-]+|[A-Za-z0-9~-][A-Za-z0-9._~-]*"
)
NAME_LIMIT: Final = 214


def a_dependency_name(name: object) -> str:
    """`name`, if it's in npm's form. Anything else is refused with `ValueError`, which doesn't
    repeat it."""
    if not isinstance(name, str) or len(name) > NAME_LIMIT or not DEPENDENCY_NAME.fullmatch(name):
        raise ValueError("a dependency's name is in npm's form, with or without a scope")
    return name
