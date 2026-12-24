"""One at a time, whoever decides whether a secret's rotation starts (rule 21): the instance's lane
and the Warden's report of an exposure are two processes, and each looks for an open rotation before
it adds one, so two at once would each start their own.

It's a PostgreSQL advisory lock, held by a transaction of its own, so the server lets it go when
that ends, however the process ended. Its key is of the runner's lock's form (`runner_lock`), the
second of SDS's. Waiting for it is a statement, stopped at the record's statement time limit."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final

from sqlalchemy import Engine, func, select

KEY: Final = (0x534453, 2)


@contextmanager
def rotation_turn(engine: Engine) -> Iterator[None]:
    """Holds the turn for the block. Raises when the record can't be asked, or another holds the
    turn past the time limit."""
    with engine.begin() as connection:
        connection.execute(select(func.pg_advisory_xact_lock(*KEY)))
        yield
