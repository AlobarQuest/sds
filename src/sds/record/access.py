"""What the running part of an instance may do to the record: read it, and add to it.

It may also read Alembic's version table, which says which migrations are applied, so that it can
answer whether it's ready. It can't change that table.

`let_read_and_add` gives its role those rights, and takes none away. `rights_beyond` names every
other right the role holds in the record's database, for the Warden to take back: on a table, a
column, a sequence, a function, a schema, the database itself, or a setting of the server, given to
it, to PUBLIC, or to a role it belongs to; each of those that one of them owns; and what one may do
everywhere, such as a superuser. The rights PostgreSQL gives PUBLIC by default are every role's, so
they aren't named. A function that runs as its owner is, though, since it may change or remove a row
for whoever calls it.
"""

from typing import Any, Final

from sqlalchemy import Connection, Row, text

from sds.record.table import METADATA, SCHEMA

VERSION_TABLE: Final = "public.alembic_version"
READS_AND_ADDS: Final = ("SELECT", "INSERT")
READS: Final = ("SELECT",)

# The role itself, and each role it belongs to, whether it takes that role's rights as its own or
# has to change to it first; and PUBLIC, whose number is 0. A superuser belongs to no more than it
# was given.
_HOLDERS: Final = """
WITH RECURSIVE holders AS (
  SELECT oid FROM pg_catalog.pg_roles WHERE rolname = :role
  UNION
  SELECT given.roleid FROM pg_catalog.pg_auth_members given
    JOIN holders ON given.member = holders.oid
), everyone AS (SELECT oid FROM holders UNION ALL SELECT 0::oid)
"""
_MAY: Final = {
    "is a superuser": "rolsuper",
    "passes over row security": "rolbypassrls",
    "may make roles": "rolcreaterole",
    "may make databases": "rolcreatedb",
    "may copy the whole server": "rolreplication",
}
# Those that may do something everywhere, and PostgreSQL's own roles, such as one that writes to
# every table: what each may do is in no grant.
_EVERYWHERE: Final = text(
    _HOLDERS + "SELECT role.rolname AS holder, may.does FROM pg_catalog.pg_roles role"
    " JOIN holders USING (oid) CROSS JOIN LATERAL (VALUES "
    + ", ".join(f"('{does}', role.{column})" for does, column in _MAY.items())
    + ", ('is one of PostgreSQL''s own roles', starts_with(role.rolname::text, 'pg_')))"
    + " may (does, so) WHERE may.so ORDER BY 1, 2"
)
# Each thing in the database that can be granted or owned: what it is, its name, its owner, its
# grants (PostgreSQL's defaults where none was ever made), whether it's a function that runs as its
# owner, and whether it's PostgreSQL's own.
_THINGS: Final = """
things AS (
  SELECT 'database' AS what, datname::text AS name, datdba AS owner,
         coalesce(datacl, acldefault('d', datdba)) AS acl, false AS as_owner,
         'pg_database'::regclass AS catalog, oid AS thing, 0 AS part
    FROM pg_catalog.pg_database WHERE datname = current_database()
  UNION ALL
  SELECT 'schema', nspname, nspowner, coalesce(nspacl, acldefault('n', nspowner)), false,
         'pg_namespace'::regclass, oid, 0
    FROM pg_catalog.pg_namespace
  UNION ALL
  SELECT CASE relkind WHEN 'S' THEN 'sequence' ELSE 'table' END, nspname || '.' || relname,
         relowner,
         coalesce(relacl,
           acldefault(CASE relkind WHEN 'S' THEN 's'::"char" ELSE 'r' END, relowner)),
         false, 'pg_class'::regclass, c.oid, 0
    FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
   WHERE relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
  UNION ALL
  SELECT 'column', nspname || '.' || relname || '.' || attname, relowner, attacl, false,
         'pg_class'::regclass, c.oid, attnum
    FROM pg_catalog.pg_attribute a JOIN pg_catalog.pg_class c ON c.oid = a.attrelid
    JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
   WHERE attacl IS NOT NULL AND NOT attisdropped
  UNION ALL
  SELECT 'function', nspname || '.' || proname, proowner,
         coalesce(proacl, acldefault('f', proowner)), prosecdef, 'pg_proc'::regclass, p.oid, 0
    FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
  UNION ALL
  -- No one owns a server's setting, so its first superuser, 10, stands for the owner.
  SELECT 'server setting', parname, 10, paracl, false, 'pg_parameter_acl'::regclass, oid, 0
    FROM pg_catalog.pg_parameter_acl
)
"""
_OWNED: Final = text(
    f"{_HOLDERS}, {_THINGS} SELECT what, name, role.rolname AS holder FROM things"
    " JOIN holders ON holders.oid = things.owner JOIN pg_catalog.pg_roles role ON role.oid = owner"
    " WHERE what <> 'column' ORDER BY 1, 2"
)
# A right made with the database itself (`pg_init_privs`, type `i`) is PostgreSQL's default; one an
# extension made isn't. `as_public` is
# whether PUBLIC holds it, on a thing the database wasn't made with rights of its own for.
_GRANTED: Final = text(f"""{_HOLDERS}, {_THINGS}
SELECT what, name, given.privilege_type AS privilege, given.is_grantable AS may_give, as_owner,
       coalesce(role.rolname, 'PUBLIC') AS holder, given.grantee = 0 AND NOT EXISTS (
         SELECT FROM pg_catalog.pg_init_privs made
          WHERE made.privtype = 'i' AND made.classoid = things.catalog
            AND made.objoid = things.thing AND made.objsubid = things.part) AS as_public
  FROM things CROSS JOIN LATERAL aclexplode(acl) given
  JOIN everyone ON everyone.oid = given.grantee
  LEFT JOIN pg_catalog.pg_roles role ON role.oid = given.grantee
 WHERE given.grantee <> things.owner AND NOT EXISTS (
   SELECT FROM pg_catalog.pg_init_privs made CROSS JOIN LATERAL aclexplode(made.initprivs) at_first
    WHERE made.privtype = 'i' AND made.classoid = things.catalog AND made.objoid = things.thing
      AND made.objsubid = things.part AND at_first.grantee = given.grantee
      AND at_first.privilege_type = given.privilege_type
      AND at_first.is_grantable = given.is_grantable)
 ORDER BY 1, 2, 3, 6
""")


# What every role may do in a database, by default, and in the schema everyone shares.
_IN_THE_DATABASE: Final = frozenset({"CONNECT", "TEMPORARY"})
_IN_SCHEMAS: Final = frozenset({SCHEMA, "public", "information_schema"})
# PostgreSQL's views of what a role may see, which every role reads.
_EVERYONES_VIEWS: Final = "information_schema."


def _on_tables() -> dict[str, tuple[str, ...]]:
    """The rights the running role has on each table, by the table's name."""
    rights: dict[str, tuple[str, ...]] = {VERSION_TABLE: READS}
    rights.update((f"{SCHEMA}.{table.name}", READS_AND_ADDS) for table in METADATA.sorted_tables)
    return rights


def let_read_and_add(connection: Connection, role: str) -> None:
    """Run by the record's owner after each migration. The role's name is the instance's."""
    to_role = f"TO {connection.dialect.identifier_preparer.quote_identifier(role)}"
    connection.execute(text(f"GRANT USAGE ON SCHEMA {SCHEMA} {to_role}"))
    for table, rights in _on_tables().items():
        connection.execute(text(f"GRANT {', '.join(rights)} ON {table} {to_role}"))


def rights_beyond(connection: Connection, role: str) -> tuple[str, ...]:
    """Each right `role` holds that it isn't meant to have, named. It only reads."""
    given = {"role": role}
    everywhere = [
        _through(row.holder, role, row.does) for row in connection.execute(_EVERYWHERE, given)
    ]
    owned = [
        _through(row.holder, role, f"owns the {row.what} {row.name}")
        for row in connection.execute(_OWNED, given)
    ]
    granted = [
        _through(row.holder, role, _said(row))
        for row in connection.execute(_GRANTED, given)
        if not _is_meant(row)
    ]
    return (*everywhere, *owned, *granted)


def _is_meant(right: Row[Any]) -> bool:
    """Whether the running role is meant to have the right, or every role has it by default."""
    if right.may_give:
        return False
    if right.what == "database":
        return right.privilege in _IN_THE_DATABASE
    if right.what == "schema":
        return right.privilege == "USAGE" and right.name in _IN_SCHEMAS
    if right.what == "function":
        return right.as_public and not right.as_owner
    if right.as_public and right.name.startswith(_EVERYONES_VIEWS):
        return right.privilege == "SELECT"
    table = right.name.rpartition(".")[0] if right.what == "column" else right.name
    return right.privilege in _on_tables().get(table, ())


def _said(right: Row[Any]) -> str:
    said = f"{right.privilege} on the {right.what} {right.name}"
    if right.as_owner:
        said += ", which runs as its owner"
    return f"{said}, and may give it to others" if right.may_give else said


def _through(holder: str, role: str, right: str) -> str:
    return right if holder == role else f"{right}, through {holder}"
