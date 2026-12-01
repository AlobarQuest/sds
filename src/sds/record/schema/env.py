"""What Alembic runs to apply migrations. It's reached through `sds.record.migrate` alone.

Alembic fills `alembic.context` and `alembic.op` when it runs, so Pyright's answer on their names
isn't steady (code-standards ADR-0004). Their classes are ordinary code, so they give one answer.
"""

from importlib import import_module
from typing import cast

from alembic.runtime.environment import EnvironmentContext

context = cast(EnvironmentContext, import_module("alembic.context"))

context.configure(connection=context.config.attributes["connection"])
with context.begin_transaction():
    context.run_migrations()
