"""The client's record: its database, the two roles, and the migrations (rules 28, 29). The
migrations run only where the record isn't whole yet: a standing record is a release's to change.
Both passwords go on standard input, and the database is told to log no statement (rule 23)."""

from pathlib import Path
from typing import Final

from kit_derived import ENVIRONMENT, instances_settings
from kit_networks import write_if_other
from kit_run import EXEC_CAP, EXEC_LIMIT, Kit, check_runs_as_given, couldnt_check, failed
from kit_settings import INSTANCE, RECORD

from sds.landlord.vendors import NewResource

# Asked over TCP: while the image first sets the database up, it answers on its own socket alone.
READY: Final = ("sh", "-c", 'pg_isready -q -h 127.0.0.1 -U "$POSTGRES_USER"')
PSQL: Final = 'psql -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d '
# Made whole, each prints one line.
WHOLE: Final = """
SELECT 'role' FROM pg_roles WHERE rolname IN (:'owner', :'running');
SELECT 'database' FROM pg_database
  WHERE datname = :'database' AND pg_get_userbyid(datdba) = :'owner';
"""
MAKE: Final = """
SET log_statement = 'none';
SET log_min_error_statement = 'panic';
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'owner', :'owner_password')
  WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'owner') \\gexec
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'running', :'running_password')
  WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'running') \\gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'database', :'owner')
  WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'database') \\gexec
"""
# The grants come last, so a record with its tables and no grant is one left unfinished.
MIGRATED: Final = """
SELECT count(*) FROM pg_class
  WHERE oid = to_regclass('record.entries') AND has_table_privilege(:'running', oid, 'INSERT');
"""
SETTINGS_FOLDER: Final = "opt/sds"
SETTINGS_FILE: Final = "/etc/sds/settings.toml"
MIGRATE_ANSWERS: Final = {1: failed, 2: failed, 3: couldnt_check}


def new_resource(kit: Kit, name: str, part: str) -> NewResource:
    """Where a new part of the client's goes in Coolify: on its instance network, in its limits."""
    limits = kit.settings.limits[part]
    return NewResource(
        name=name,
        project=kit.project,
        environment=ENVIRONMENT,
        server=kit.settings.coolify["server"],
        destination=kit.destinations[kit.names.instance_network],
        cpu_millicores=limits.cpu_millicores,
        memory_mib=limits.memory_mib,
    )


def record(kit: Kit) -> bool:
    """The record's database server, its two roles, and its database."""
    changed, name, image = False, kit.names.record, kit.settings.images[RECORD]
    uuid = kit.coolify.database_named(kit.project, ENVIRONMENT, name)
    if uuid is None:
        uuid = kit.coolify.create_database(new_resource(kit, name, RECORD), image)
        changed = True
    elif kit.runs(uuid) is None:
        kit.coolify.start_database(uuid)
        changed = True
    # Coolify names a database's container by its uuid.
    kit.record = uuid
    found = kit.until("the record's database", lambda: kit.runs(uuid))
    check_runs_as_given(found, image, kit.settings.limits[RECORD])
    kit.until("the record's database, ready", lambda: _ready(kit))
    if _ask(kit, "postgres", _named(kit) + WHOLE).split() == ["role", "role", "database"]:
        return changed
    passwords = {
        "owner_password": kit.secrets["record_owner_password"].reveal(),
        "running_password": kit.secrets["record_password"].reveal(),
    }
    _ask(kit, "postgres", _named(kit) + _set(passwords) + MAKE)
    return True


def _ready(kit: Kit) -> bool | None:
    ran = kit.server.execute(kit.record, READY, "/", EXEC_LIMIT, EXEC_CAP)
    return True if ran.exit_code == 0 else None


def _named(kit: Kit) -> str:
    instance = kit.settings.instance
    return _set(
        {
            "owner": instance["record_owner_role"],
            "running": instance["record_role"],
            "database": instance["record_database"],
        }
    )


def _set(values: dict[str, str]) -> str:
    """psql's variables. No name or password the settings let through holds a quote."""
    return "".join(f"\\set {name} '{value}'\n" for name, value in values.items())


def _ask(kit: Kit, database: str, sql: str) -> str:
    """What psql prints for `sql`, run in the database's own container as its superuser."""
    command = ["docker", "exec", "-i", kit.record, "sh", "-c", f"{PSQL}'{database}'"]
    ran = kit.server.run(command, sql)
    if ran.code != 0:
        raise failed(f"psql exited {ran.code} on the record's {database} database")
    return ran.output


def migrations(kit: Kit) -> bool:
    """The record's tables and grants, by the instance's own command, as the record's owner."""
    path = kit.root / SETTINGS_FOLDER / kit.settings.name / "instance.settings.toml"
    changed = write_if_other(path, instances_settings(kit.settings, kit.landlord, kit.record))
    if _ask(kit, kit.settings.instance["record_database"], _named(kit) + MIGRATED).strip() == "1":
        return changed
    password = kit.secrets["record_owner_password"].reveal()
    ran = kit.server.run(_migrate(kit, path), password)
    if ran.code != 0:
        answer = MIGRATE_ANSWERS.get(ran.code, couldnt_check)
        raise answer(f"sds-migrate-record exited {ran.code}")
    return True


def _migrate(kit: Kit, settings: Path) -> list[str]:
    limits = kit.settings.limits[INSTANCE]
    return [
        *("docker", "run", "--rm", "-i", "--network", kit.names.instance_network),
        *("--cpus", f"{limits.cpu_millicores / 1000:g}", "--memory", f"{limits.memory_mib}m"),
        *("--volume", f"{settings}:{SETTINGS_FILE}:ro"),
        *("--entrypoint", "/app/.venv/bin/sds-migrate-record", kit.settings.images[INSTANCE]),
        *("--settings", SETTINGS_FILE),
    ]
