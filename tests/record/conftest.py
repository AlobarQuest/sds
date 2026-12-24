"""A database for each test run, on the PostgreSQL 16 server that one variable names.

A record's rows can't be deleted, so each test uses its own work. The database and the roles have
names of their own in each run, because a run of `make check` can start others inside it.
"""

import os
import re
import secrets
import threading
import time
from contextlib import contextmanager

import psycopg
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from sds.checks.pytest_check import TEST_DATABASE as VARIABLE
from sds.record.access import let_read_and_add
from sds.record.engine import open_engine
from sds.record.errors import RefusedOnboardingError
from sds.record.member_entries import MemberName, is_repeat
from sds.record.migrate import VERSIONS, migrate
from sds.record.onboarding_approval import refusal_of_onboarding
from sds.record.postgres_record import PostgresMemberRecord, PostgresRecord
from sds.record.rows import MEMBER_ROWS
from sds.record.samples import about_member, every_kind
from sds.record.secret_screen import screen

TEST_NAME = re.compile(r"sds_test(_[a-z0-9_]+)?")
WAIT_SECONDS = 20


def read_test_address(environment):
    """No message here repeats the address, because it can hold a password."""
    __tracebackhide__ = True  # pytest shows a frame's arguments, and this one's is the environment
    if not environment.get(VARIABLE):
        raise RuntimeError(f"{VARIABLE} isn't set; it's the address of a PostgreSQL test database")
    url = make_url(environment[VARIABLE])
    if not TEST_NAME.fullmatch(url.database or ""):
        raise RuntimeError(f"{VARIABLE} names a database that isn't a test's")
    if not url.host or url.query:
        raise RuntimeError(f"{VARIABLE} has to name a host, and can't have options")
    return url.set(drivername="postgresql")


class Server:
    """The server, and the roles and databases that this run makes on it."""

    def __init__(self, url):
        self.url = url
        self.prefix = f"{url.database}_{secrets.token_hex(4)}"
        self.owner = f"{self.prefix}_owner"
        self.running = f"{self.prefix}_running"
        self.databases = []
        self.engine = create_engine(
            url.set(drivername="postgresql+psycopg"), isolation_level="AUTOCOMMIT"
        )

    def run(self, statement):
        with self.engine.connect() as connection:
            connection.execute(text(statement))

    def make_roles(self):
        for role in (self.owner, self.running):
            self.run(f"CREATE ROLE {role} LOGIN")

    def make_database(self, template="template0"):
        name = f"{self.prefix}_{len(self.databases)}"
        self.run(f"CREATE DATABASE {name} OWNER {self.owner} TEMPLATE {template}")
        self.databases.append(name)
        return Database(self, name)

    def drop_everything(self):
        for name in self.databases:
            self.run(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        for role in (self.owner, self.running):
            self.run(f"DROP ROLE IF EXISTS {role}")
        self.engine.dispose()


# The roles the test server asks for a password, by the group they're in. The server lets everyone
# else in without one, so a test that has to see a password refused puts its role in here.
PASSWORD_ROLES = "sds_test_password_roles"
# One run at a time writes the server's file of who signs in how; the number is made up.
SIGN_IN_LOCK = 7_044_704
SIGN_IN_FILE = "pg_read_file(current_setting('hba_file'))"
# Its first rule that fits a role is the one used, so the group's go first. The rules are read
# before the file is written, since a copy empties it as it starts.
GROUP_FIRST = f"""
CREATE TEMPORARY TABLE rules AS SELECT n, line FROM (
  VALUES (-1, 'local all +{PASSWORD_ROLES} scram-sha-256'),
         (0, 'host all +{PASSWORD_ROLES} all scram-sha-256')
  UNION ALL SELECT n, line FROM regexp_split_to_table({SIGN_IN_FILE}, E'\\n')
    WITH ORDINALITY AS old (line, n) WHERE line <> '' AND left(line, 1) <> '#'
) given (n, line)
"""
WRITTEN = """
COPY (SELECT line FROM rules ORDER BY n) TO '{path}'
  (FORMAT csv, QUOTE E'\\x01', DELIMITER E'\\x02')
"""


def passwords_are_asked_of(server, role):
    """Has the server ask `role` for its password, once this has returned."""
    with server.engine.connect() as connection:

        def one(statement):
            return connection.exec_driver_sql(statement).scalar()

        one(f"SELECT pg_advisory_lock({SIGN_IN_LOCK})")
        try:
            if one(f"SELECT to_regrole('{PASSWORD_ROLES}')") is None:
                connection.exec_driver_sql(f"CREATE ROLE {PASSWORD_ROLES} NOLOGIN")
            if PASSWORD_ROLES not in str(one(f"SELECT {SIGN_IN_FILE}")):
                path = one("SHOW hba_file")
                connection.exec_driver_sql(GROUP_FIRST)
                connection.exec_driver_sql(WRITTEN.format(path=path))
                connection.exec_driver_sql("DROP TABLE rules")
                one("SELECT pg_reload_conf()")
        finally:
            one(f"SELECT pg_advisory_unlock({SIGN_IN_LOCK})")
        connection.exec_driver_sql(f"GRANT {PASSWORD_ROLES} TO {role}")
    _wait_until_asked(server.url.set(username=role, password=None))


def _wait_until_asked(url):
    """The server takes its new rules a moment after it's told to."""
    deadline = time.monotonic() + WAIT_SECONDS
    while _signs_in(url):
        assert time.monotonic() < deadline, "the server still asks for no password"
        time.sleep(0.05)


def _signs_in(url):
    address = url.set(drivername="postgresql").render_as_string(hide_password=False)
    try:
        psycopg.connect(address, connect_timeout=WAIT_SECONDS).close()
    except psycopg.OperationalError:
        return False
    return True


def set_password(server, role, password):
    """`password` is one, or its verifier, whose colons aren't a statement's parameters."""
    with server.engine.connect() as connection:
        connection.exec_driver_sql(f"ALTER ROLE {role} PASSWORD '{password}'")


def opens(database, password):
    """Whether the running part's role signs in to `database` with `password`."""
    url = database.server.url.set(database=database.name, username=database.server.running)
    return _signs_in(url.set(password=password))


class Database:
    """One database, opened as its owner, as the running part, or as the server's own user."""

    def __init__(self, server, name):
        self.server = server
        self.name = name
        self.engines = {}

    def address(self, role=None):
        url = self.server.url.set(database=self.name)
        if role is not None:
            url = url.set(username=getattr(self.server, role), password=None)
        return url.render_as_string(hide_password=False)

    def engine(self, role=None):
        if role not in self.engines:
            self.engines[role] = open_engine(self.address(role))
        return self.engines[role]

    def migrated(self):
        migrate(self.engine("owner"))
        return self

    def in_service(self):
        """Migrated, and the running part can read and add, as in an instance."""
        self.migrated()
        with self.engine("owner").begin() as connection:
            let_read_and_add(connection, self.server.running)
        return self

    def record(self, role="running"):
        return PostgresRecord(self.engine(role))

    def member_record(self, role="running"):
        return PostgresMemberRecord(self.engine(role))

    def rows(self, work, columns="*"):
        with self.engine("owner").connect() as connection:
            statement = text(f"SELECT {columns} FROM record.entries WHERE work = :work ORDER BY 1")
            return [tuple(row) for row in connection.execute(statement, {"work": work})]

    def member_rows(self, member, columns="*"):
        statement = text(
            f"SELECT {columns} FROM record.member_entries "
            "WHERE client = :client AND member = :member ORDER BY number"
        )
        with self.engine("owner").connect() as connection:
            values = {"client": member.client, "member": member.name}
            return [tuple(row) for row in connection.execute(statement, values)]

    def close(self):
        for engine in self.engines.values():
            engine.dispose()
        self.engines = {}


def started_record(stack, password):
    """A migrated record of its own, whose running role signs in with `password`: its server's
    address, its database, and the running role's name."""
    server = Server(read_test_address(os.environ))
    stack.callback(server.drop_everything)
    server.make_roles()
    for role in (server.owner, server.running):
        server.run(f"ALTER ROLE {role} PASSWORD '{password}'")
    database = server.make_database()
    owner = server.url.set(database=database.name, username=server.owner, password=password)
    engine = open_engine(owner.render_as_string(hide_password=False))
    migrate(engine)
    with engine.begin() as connection:
        let_read_and_add(connection, server.running)
    engine.dispose()
    return server.url, database.name, server.running


@pytest.fixture
def read_address():
    return read_test_address


@pytest.fixture(scope="session")
def server():
    server = Server(read_test_address(os.environ))
    try:
        server.make_roles()
        yield server
    finally:
        server.drop_everything()


@pytest.fixture(scope="session")
def database(server):
    """The database that tests share, each with its own work."""
    database = server.make_database().in_service()
    yield database
    database.close()


@pytest.fixture
def new_database(server):
    """Makes a database that a test can change: empty, or a copy of another."""
    made = []

    def make(template=None):
        if template is not None:
            template.close()
        made.append(server.make_database(template.name if template else "template0"))
        return made[-1]

    yield make
    for database in made:
        database.close()
        server.run(f"DROP DATABASE {database.name} WITH (FORCE)")


@pytest.fixture
def record(database):
    return database.record()


@pytest.fixture
def member_record(database):
    return database.member_record()


@pytest.fixture
def work():
    return f"work-{secrets.token_hex(6)}"


@pytest.fixture
def member():
    """A member that no other test names. Its client is new too."""
    return MemberName(client=f"client-{secrets.token_hex(6)}", name="member-1")


@pytest.fixture
def state():
    """PostgreSQL's own code for why it refused."""
    return lambda refused: getattr(refused.value.orig, "sqlstate", None)


ROW = {
    "kind": "Moved",
    "stage": "Intake",
    "round": 1,
    "name": "",
    "by_kind": "an instance",
    "by_name": "instance-1",
    "at": "2026-01-01T00:00:00+00:00",
    "zone": "+00:00",
    "body": "{}",
}


@pytest.fixture
def insert():
    """Puts a row in without the path. A value of None leaves its column out."""

    def insert(connection, work, **values):
        row = {
            name: value
            for name, value in (ROW | {"work": work} | values).items()
            if value is not None
        }
        names = ", ".join(row)
        marks = ", ".join(f":{name}" for name in row)
        connection.execute(text(f"INSERT INTO record.entries ({names}) VALUES ({marks})"), row)

    return insert


MEMBER_ROW = {
    "kind": "Reported",
    "name": "a fact",
    "by_kind": "a module",
    "by_name": "module-1",
    "at": "2026-01-01T00:00:00+00:00",
    "zone": "+00:00",
    "body": '{"happened": "a backup ran"}',
}


@pytest.fixture
def insert_member():
    """Puts a row about a member in without the path. A value of None leaves its column out."""

    def insert(connection, about, **values):
        place = {"client": about.client, "member": about.name}
        row = {
            name: value
            for name, value in (MEMBER_ROW | place | values).items()
            if value is not None
        }
        names = ", ".join(row)
        marks = ", ".join(f":{name}" for name in row)
        statement = f"INSERT INTO record.member_entries ({names}) VALUES ({marks})"
        connection.execute(text(statement), row)

    return insert


# The members that `filled` holds entries about: one name under two clients.
FILLED_MEMBERS = (MemberName("client-a", "member-1"), MemberName("client-b", "member-1"))


@pytest.fixture(scope="session")
def filled(server):
    """Every kind of entry in two pieces of work, entries about two members, and no running part.

    Nothing changes it.
    """
    database = server.make_database().migrated()
    for work in ("work-a", "work-b"):
        for entry in every_kind(work):
            database.record("owner").add(entry)
    for member in FILLED_MEMBERS:
        for entry in about_member(member):
            database.member_record("owner").add(entry)
    database.close()
    return database


# The start of the baseline, which says the two names that Alembic reads and reaches its operations.
START = (VERSIONS / "0001_baseline.py").read_text().partition("ACTOR_KINDS")[0]
UPGRADE = """
def upgrade():
    for statement in {statements!r}:
        op.execute(statement)
"""


@pytest.fixture
def next_migration(tmp_path):
    def write(*statements):
        start = START.replace('"0001_baseline"', '"0003_next"')
        start = start.replace("None", '"0002_member_entries"')
        (tmp_path / "0003_next.py").write_text(start + UPGRADE.format(statements=statements))
        return (VERSIONS, tmp_path)

    return write


class Threads:
    """Adds that run at the same time, each on its own connection."""

    def __init__(self, database):
        self.database = database
        self.threads = []
        self.errors = []

    def start(self, act, *arguments):
        def run():
            try:
                act(*arguments)
            except Exception as error:
                self.errors.append(error)

        self.threads.append(threading.Thread(target=run, daemon=True))
        self.threads[-1].start()

    def wait_until_held(self, count):
        """Return when this many connections wait for a lock on the database, and not before."""
        deadline = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < deadline:
            if self._held() == count:
                return
            time.sleep(0.01)
        raise AssertionError(f"{self._held()} connections wait for a lock, not {count}")

    def _held(self):
        statement = text(
            "SELECT count(*) FROM pg_stat_activity "
            "WHERE datname = :name AND wait_event_type = 'Lock'"
        )
        with self.database.server.engine.connect() as connection:
            return connection.execute(statement, {"name": self.database.name}).scalar_one()

    def finish(self):
        for thread in self.threads:
            thread.join(WAIT_SECONDS)
        assert not any(thread.is_alive() for thread in self.threads)


@pytest.fixture
def threads(database):
    return Threads(database)


@pytest.fixture
def held(database):
    """A connection that holds the work's lock until the block ends."""

    @contextmanager
    def held(work):
        with database.engine("running").begin() as connection:
            connection.execute(text("SELECT record.lock_work(:work)"), {"work": work})
            yield connection

    return held


@pytest.fixture
def held_member(database):
    """A connection that holds the member's lock until the block ends."""

    @contextmanager
    def held(member):
        with database.engine("running").begin() as connection:
            values = {"client": member.client, "member": member.name}
            connection.execute(text("SELECT record.lock_member(:client, :member)"), values)
            yield connection

    return held


class InMemoryMemberRecord:
    """Meets the member record's contract, and `MemberList`'s, in memory, refusing what
    `PostgresMemberRecord` refuses.

    The broken records in `tests/record/test_member_conformance.py` each change one part of it.
    """

    def __init__(self):
        self.kept = []

    def entries(self, member):
        return tuple(entry for entry in self.kept if entry.member == member)

    def members(self, client):
        names = sorted({entry.member.name for entry in self.kept if entry.member.client == client})
        return tuple(MemberName(client=client, name=name) for name in names)

    def add(self, entry):
        self.check_kind(entry)
        self.screen(entry)
        if self.is_repeat(entry):
            return
        self.check_onboarding(entry)
        self.keep(entry)

    def check_onboarding(self, entry):
        kept = [each for each in self.kept if each.member == entry.member]
        refusal = refusal_of_onboarding(kept, entry)
        if refusal is not None:
            raise RefusedOnboardingError(f"{MEMBER_ROWS.about(entry)}, is refused: {refusal}")

    def check_kind(self, entry):
        MEMBER_ROWS.check_kind(entry)

    def screen(self, entry):
        screen(entry)

    def is_repeat(self, entry):
        return is_repeat(self.kept, entry)

    def keep(self, entry):
        self.kept.append(entry)
