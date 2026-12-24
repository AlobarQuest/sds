"""The client's record: its database, the two roles, and the migrations (rules 28, 29). The
migrations run only where the record isn't whole yet: a standing record is a release's to change.
Where it's whole, a run asks only what the running role may do in it, which changes nothing, so a
right it isn't meant to have stops every run until it's taken away (rules 26, 28). Only a record one
release ahead of the image doesn't stop it: what's found there is left for a person to judge.
Both passwords go on standard input, and the database is told to log no statement (rule 23).

And two checks of the record's backups, which change nothing: whether the landlord's list names the
record, so that the landlord can back it up, and whether the client has a bucket for them, which a
person makes (`docs/operations/landlord-backups.md`)."""

from dataclasses import asdict
from pathlib import Path
from typing import Final

from kit_derived import (
    BUCKETS_SETTING,
    CLIENTS_FILE,
    ENVIRONMENT,
    SETTINGS_FOLDER,
    Names,
    instances_settings,
    records_entry,
)
from kit_landlord import healths_answer
from kit_networks import write_if_other
from kit_run import (
    EXEC_CAP,
    EXEC_LIMIT,
    PYTHON,
    Kit,
    a_persons_step,
    check_runs_as_given,
    couldnt_check,
    failed,
)
from kit_server import Server
from kit_settings import INSTANCE, RECORD, KitSettings

from sds.checks.json_object import object_from
from sds.checks.result import Answer, Result
from sds.landlord.clients import ListError, clients_from
from sds.landlord.vendors import NewResource, VendorFailed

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
SETTINGS_FILE: Final = "/etc/sds/settings.toml"
OWNERS_ANSWERS: Final = {1: failed, 2: failed, 3: couldnt_check}
# Prints, as a JSON object, each right the running role isn't meant to have, and whether the record
# is one release ahead of this image, as on the way back: on the instance's own settings, by the
# record's own check, with the owner's password on standard input. It exits 2 when it refuses to
# start, and 3 when the rights can't be read.
RIGHTS: Final = """
import json, sys
from sqlalchemy.exc import SQLAlchemyError
from sds.instance.as_the_owner import COULDNT_CHECK, REFUSES_TO_START, the_owner
from sds.instance.outside_settings import RECORD_DATABASE, RECORD_ROLE
from sds.record.access import rights_beyond
from sds.record.migrate import Standing, standing

owner = the_owner("record's rights", "Say what the running role may do.", None, None)
if owner is None:
    sys.exit(REFUSES_TO_START)
engine = owner.open(owner.settings.value_of(RECORD_DATABASE))
try:
    with engine.connect() as connection:
        rights = rights_beyond(connection, owner.settings.value_of(RECORD_ROLE))
        ahead = standing(connection) is Standing.ONE_AHEAD
except SQLAlchemyError as error:
    print(json.dumps(dict(event="the rights can't be read", error=type(error).__name__)))
    sys.exit(COULDNT_CHECK)
print(json.dumps(dict(rights=rights, one_ahead=ahead)))
"""
BEYOND: Final = "the running role holds rights on the record that it isn't meant to have"
LISTED: Final = "record on the landlord's list"
BACKUPS: Final = "record's backups"
# Prints, as a JSON object, the answer to whether the landlord has somewhere to put the client's
# backups, and the reason: on its own settings, as its own user, by its own readers. What isn't
# there is failed, and what's there and can't be read is couldn't check. The credential never leaves
# it.
NO_BUCKET: Final = f"""
import json, os, sys
from pathlib import Path
from sds.checks.result import Answer
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.identity_and_secrets.store import Read
from sds.landlord.backup_settings import read_buckets, read_storage_credential
from sds.landlord.backups import NO_BACKUPS, NO_BUCKET
from sds.landlord.clients import ListError

def found():
    path = os.environ.get("{BUCKETS_SETTING}")
    if not path:
        return Answer.FAILED, NO_BACKUPS
    try:
        os.lstat(path)
        bucket = read_buckets(Path(path)).get(sys.argv[1])
    except FileNotFoundError:
        return Answer.FAILED, "the buckets file isn't there"
    except OSError as error:
        return Answer.COULDNT_CHECK, "the buckets file can't be read: " + type(error).__name__
    except ListError as error:
        return Answer.COULDNT_CHECK, str(error)
    if bucket is None:
        return Answer.FAILED, NO_BUCKET
    credential = read_storage_credential(bucket)
    if not isinstance(credential, str):
        return Answer.PASSED, ""
    missing = PlacedFile(bucket.credential).read().answer is Read.NOT_THERE
    return (Answer.FAILED if missing else Answer.COULDNT_CHECK), credential

answer, reason = found()
print(json.dumps(dict(answer=answer.value, reason=reason)))
"""
A_BUCKET: Final = (
    "give the client a bucket for its backups, as `docs/operations/landlord-backups.md` says, with"
    " the landlord's two settings for it in the settings file, and run this again"
)


def clients_folder(kit: Kit) -> Path:
    """What the kit keeps on the server for the client."""
    return kit.root / SETTINGS_FOLDER / kit.settings.name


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


def records_database(kit: Kit) -> bool:
    """The record's database server in Coolify, started when it isn't running. The landlord's list
    names it by the uuid found here."""
    changed, name = False, kit.names.record
    uuid = kit.coolify.database_named(kit.project, ENVIRONMENT, name)
    if uuid is None:
        image = kit.settings.images[RECORD]
        uuid = kit.coolify.create_database(new_resource(kit, name, RECORD), image)
        changed = True
    elif kit.runs(uuid) is None:
        kit.coolify.start_database(uuid)
        changed = True
    # Coolify names a database's container by its uuid.
    kit.record = uuid
    return changed


def record(kit: Kit) -> bool:
    """The record's database server as the settings give it, its two roles, and its database."""
    found = kit.until("the record's database", lambda: kit.runs(kit.record))
    check_runs_as_given(found, kit.settings.images[RECORD], kit.settings.limits[RECORD])
    kit.until("the record's database, ready", lambda: _ready(kit))
    if _ask(kit, "postgres", _named(kit) + WHOLE).split() == ["role", "role", "database"]:
        return False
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
    """The record's tables and grants, by the instance's own command, as the record's owner. That
    command ends with the check of the running role's rights, so a record that's whole already is
    asked for that check alone."""
    path = clients_folder(kit) / "instance.settings.toml"
    changed = write_if_other(path, instances_settings(kit.settings, kit.landlord, kit.record))
    if _ask(kit, kit.settings.instance["record_database"], _named(kit) + MIGRATED).strip() == "1":
        _check_the_rights(kit, path)
        return changed
    _as_the_owner(kit, path, "sds-migrate-record", "/app/.venv/bin/sds-migrate-record")
    return True


def _check_the_rights(kit: Kit, settings: Path) -> None:
    said = object_from(_as_the_owner(kit, settings, "the rights check", PYTHON, "-c", RIGHTS)) or {}
    rights, ahead = said.get("rights"), said.get("one_ahead")
    if not isinstance(rights, list) or not isinstance(ahead, bool):
        raise couldnt_check("the rights check didn't say what the running role may do")
    if not all(isinstance(right, str) for right in rights):
        raise couldnt_check("the rights check named a right that isn't text")
    if not rights:
        return
    found = f"{BEYOND}: {', '.join(rights)}"
    if not ahead:
        raise failed(f"{found}. Take each away as the database's administrator, and run this again")
    # The last release's code can't tell what the newer one gave the role, so a person does.
    kit.also_left(
        f"look at the record's rights, which this release can't judge, since the record is one"
        f" release ahead of it: {found}"
    )


def _as_the_owner(kit: Kit, settings: Path, what: str, entrypoint: str, *arguments: str) -> str:
    """What the instance's image prints, run on the client's instance network with the owner's
    password on its standard input. `what` names it where it doesn't exit 0."""
    limits = kit.settings.limits[INSTANCE]
    command = [
        *("docker", "run", "--rm", "-i", "--network", kit.names.instance_network),
        *("--cpus", f"{limits.cpu_millicores / 1000:g}", "--memory", f"{limits.memory_mib}m"),
        *("--volume", f"{settings}:{SETTINGS_FILE}:ro"),
        *("--entrypoint", entrypoint, kit.settings.images[INSTANCE]),
        *(*arguments, "--settings", SETTINGS_FILE),
    ]
    ran = kit.server.run(command, kit.secrets["record_owner_password"].reveal())
    if ran.code != 0:
        # Its last log line's fixed text and its error's type, which hold no secret (rule 23).
        line = object_from((ran.output.splitlines() or [""])[-1]) or {}
        why = ", ".join(
            each for each in (line.get("event"), line.get("error")) if isinstance(each, str)
        )
        reason = f"{what} exited {ran.code}" + (f": {why}" if why else "")
        raise OWNERS_ANSWERS.get(ran.code, couldnt_check)(reason)
    return ran.output


def listed_check(server: Server, settings: KitSettings, landlord: str) -> Result:
    """Whether the landlord's list names the record as a run of the kit would, by the uuid of a
    database of the record's image on the client's instance network, and the landlord calls that
    list good."""
    try:
        held = server.read_file(landlord, CLIENTS_FILE)
        if held is None:
            return Result(LISTED, Answer.FAILED, "the landlord has no list yet")
        said = healths_answer(server, landlord, "list")
        if said == Answer.FAILED.value:
            reason = f"the landlord's list is bad: `docker logs {landlord}` names each problem"
            return Result(LISTED, Answer.FAILED, reason)
        if said != Answer.PASSED.value:
            return Result(LISTED, Answer.COULDNT_CHECK, "the landlord doesn't say its list is good")
        client = clients_from(held).get(settings.name)
        if client is None or client.record is None:
            return Result(LISTED, Answer.FAILED, "the landlord's list doesn't name the record")
        given = asdict(client.record)
        wanted = records_entry(settings, client.record.uuid)
        if others := [key for key in wanted if given[key] != wanted[key]]:
            reason = f"the landlord's list gives the record another {' and '.join(others)}"
            return Result(LISTED, Answer.FAILED, reason)
        database = server.details(client.record.uuid)
    except ListError as error:
        # Not swallowed: the reason names each problem by its key.
        return Result(LISTED, Answer.FAILED, str(error))
    except VendorFailed as error:
        # Not swallowed: what can't be read is couldn't check, with the reason.
        return Result(LISTED, Answer.COULDNT_CHECK, str(error))
    if database is None:
        reason = "no container has the uuid the landlord's list gives the record"
        return Result(LISTED, Answer.COULDNT_CHECK, reason)
    network = Names(settings.name).instance_network
    if database.image != settings.images[RECORD] or network not in database.networks:
        reason = "the uuid the landlord's list gives the record isn't its database's"
        return Result(LISTED, Answer.FAILED, reason)
    return Result(LISTED, Answer.PASSED)


def backups_check(server: Server, settings: KitSettings, landlord: str) -> Result:
    """Whether the landlord, as it runs now, has a bucket for the client's backups, and can read its
    credential. A file that's there and can't be read is couldn't check."""
    asked = (PYTHON, "-c", NO_BUCKET, settings.name)
    try:
        ran = server.execute(landlord, asked, "/", EXEC_LIMIT, EXEC_CAP)
    except VendorFailed as error:
        # Not swallowed: what can't be asked is couldn't check, with the reason.
        return Result(BACKUPS, Answer.COULDNT_CHECK, str(error))
    said = object_from(ran.output) if ran.exit_code == 0 else None
    answer, why = (said or {}).get("answer"), (said or {}).get("reason")
    if answer == Answer.PASSED.value:
        return Result(BACKUPS, Answer.PASSED)
    if answer == Answer.FAILED.value:
        reason = f"{Names(settings.name).record} can't be backed up: {why}"
        return Result(BACKUPS, Answer.FAILED, reason)
    if answer != Answer.COULDNT_CHECK.value:
        why = "the landlord didn't say whether the client has a bucket"
    return Result(BACKUPS, Answer.COULDNT_CHECK, str(why))


def backups(kit: Kit) -> bool:
    """A record that can't be backed up is never fine, and a bucket is a person's to make, so the
    run ends there, with everything else done."""
    found = backups_check(kit.server, kit.settings, kit.landlord)
    if found.answer is Answer.COULDNT_CHECK:
        raise couldnt_check(found.reason)
    if found.answer is Answer.FAILED:
        raise a_persons_step(found.reason, A_BUCKET)
    return False
