"""Open the record's database. This is the only place an engine is made."""

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from sds.record.errors import BadAddressError

# A session in UTC gives back each time with a fixed offset. The zone is kept beside the time.
UTC_SESSION = "-c TimeZone=UTC"


def open_engine(address: str) -> Engine:
    """The address can hold a password, so it's in no message, and neither is what a row holds."""
    try:
        url = make_url(address)
        name = url.get_backend_name()
    except (ArgumentError, ValueError):
        # The library's own message can hold a part of the address.
        raise BadAddressError("the database's address can't be read") from None
    if name != "postgresql":
        raise BadAddressError("the database's address doesn't start with postgresql://")
    return create_engine(
        url.set(drivername="postgresql+psycopg"),
        hide_parameters=True,
        # `add` takes a lock and then reads what was there before it, so it needs a fresh read.
        isolation_level="READ COMMITTED",
        pool_pre_ping=True,
        connect_args={"options": UTC_SESSION},
    )
