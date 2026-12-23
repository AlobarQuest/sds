"""The instance's outside parts, built at its start from its checked settings (D-104, D-130,
D-168).

The record is the instance's PostgreSQL database, at the host, port, database, and role its settings
name; the role's password is read from the store as each connection is opened, and kept in no
address or setting. The runner's loop never waits out that read: a connection it needs is opened off
the loop (`sds.instance.off_the_loop.ConnectionsOffTheLoop`). The client's members, and each one's
parts, are read from that record by `MembersOnTheRecord`, the one reader of onboarding's entry and
the client's entries: the members, what's known of each, their version limits, their footprints'
Release parts, Make parts, and databases, their repositories, and which name npm. Whether Release
ever deployed a member's app is read from the record of work. A read that can't
reach the record is couldn't check, never none. The npm members' locked versions are read through
`NpmOnTheRecord`, which the wiring builds on the secret store station. Alerts go to alert-hub at the
host its setting names, with the token read from the store at each send. The Warden's stop is the
file at the path given, read at every ask. The landlord caller asks the landlord at the host its
setting names, with the credential placed at the path given, read at each ask; its restart, backup,
and migrate callers ask the same landlord with the same credential, the backup caller waiting as
long as the landlord's backup may take, and the migrate caller as long as its build and run of a
member's migrations may. The person's station is `not_yet`'s. Building them reaches nothing: the
first connection, the first read, and the first send are each made when they're needed. The model
station's adapter is the one the settings pick, reading the model's credential from the client's
other project at each send. When each secret SDS rotates last changed is read from SDS's own
project, for house rule 2's lane, and a rotation reads, writes, and keeps its temporaries there
through the store, the writer, and the temporaries, on the same token.
"""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from sqlalchemy import URL, Engine, event

from sds.identity_and_secrets.landlord import LandlordCaller
from sds.identity_and_secrets.landlord_backup import BACKUP_TIMEOUT, BackupCaller
from sds.identity_and_secrets.landlord_migrate import MIGRATE_TIMEOUT, MigrateCaller
from sds.identity_and_secrets.landlord_replies import Asker
from sds.identity_and_secrets.landlord_restart import RestartCaller
from sds.identity_and_secrets.model_secret import ModelSecret
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.identity_and_secrets.store import SecretStore
from sds.instance.instance_secrets import (
    TokenAtEachSend,
    ages_for,
    client_ages_for,
    client_of,
    client_store_for,
    password_into,
    store_for,
    temporaries_for,
    writer_for,
)
from sds.instance.not_yet import NoReplyYet
from sds.instance.off_the_loop import Background, ConnectionsOffTheLoop
from sds.instance.outside_settings import (
    ALERT_HUB_HOST,
    LANDLORD_HOST,
    RECORD_CONNECT_TIME_LIMIT,
    RECORD_DATABASE,
    RECORD_HOST,
    RECORD_PORT,
    RECORD_ROLE,
    RECORD_STATEMENT_TIME_LIMIT,
)
from sds.instance.run_settings import (
    CLIENT_KEY,
    MODEL_INPUT_PRICE,
    MODEL_NAME,
    MODEL_OUTPUT_PRICE,
    READ_TIMEOUT,
    model_way,
)
from sds.instance.settings import Settings
from sds.instance.wardens_stop import StopFile
from sds.instance.wiring import Outside
from sds.members_and_directives.npm_on_the_record import NpmOnTheRecord
from sds.members_and_directives.on_the_record import MembersOnTheRecord
from sds.members_and_directives.people import Client
from sds.modules.bitwarden.sdk import Sdk
from sds.modules.model_station.anthropic_api import AnthropicApi, Prices
from sds.modules.model_station.claude_subscription import ClaudeSubscription
from sds.modules.model_station.contract import TalksToAModel
from sds.modules.toolchain.launch_image import NPM_LAUNCH_IMAGE
from sds.orchestrator.entries import Entry
from sds.record.engine import open_engine
from sds.record.onboardings import Onboardings
from sds.record.postgres_record import (
    PostgresMemberList,
    PostgresMemberRecord,
    PostgresRecord,
    PostgresWorkList,
)
from sds.release.deployed import deployed_before


class PostgresRecordOfWork:
    """Meets `sds.instance.wiring.RecordOfWork` on one engine: the record, and its list of works."""

    def __init__(self, engine: Engine) -> None:
        self._record = PostgresRecord(engine)
        self._list = PostgresWorkList(engine)

    def entries(self, work: str) -> tuple[Entry, ...]:
        return self._record.entries(work)

    def add(self, entry: Entry) -> None:
        self._record.add(entry)

    def works(self) -> tuple[str, ...]:
        return self._list.works()

    def opening(self, work: str) -> Entry | None:
        return self._list.opening(work)


def outside_parts(
    settings: Settings,
    *,
    token_file: Path,
    sdk: Callable[[str, str], Sdk],
    outbound: Outbound,
    stop_file: Path,
    landlord_credential_file: Path,
    engine: Engine | None = None,
) -> Outside:
    """`engine` is the record's, when another call here opened it already."""
    store = store_for(settings, token_file, sdk)
    client = client_of(settings)
    if engine is None:
        engine = record_engine(
            settings,
            settings.value_of(RECORD_ROLE),
            lambda parameters: password_into(store, client, parameters),
        )
    timeout = settings.value_of(READ_TIMEOUT)
    member_record = PostgresMemberRecord(engine)
    listed = PostgresMemberList(engine)
    works = PostgresRecordOfWork(engine)
    members = MembersOnTheRecord(member_record, listed, client, partial(deployed_before, works))
    return Outside(
        record=works,
        engine=engine,
        member_record=member_record,
        members=members.members,
        onboardings=Onboardings(client.name, member_record, listed),
        stop=StopFile(stop_file),
        person=NoReplyYet(),
        sender=TokenAtEachSend(
            store,
            client,
            settings.value_of(ALERT_HUB_HOST),
            outbound,
            timeout,
        ),
        outbound=outbound,
        npm=lambda tokens, clock: NpmOnTheRecord(members, tokens, outbound, clock, timeout=timeout),
        whats_known=members,
        version_limits=members,
        release_parts=members,
        make_parts=members,
        databases=members,
        launch_image=NPM_LAUNCH_IMAGE,
        landlord=LandlordCaller(
            settings.value_of(LANDLORD_HOST),
            PlacedFile(landlord_credential_file),
            outbound,
            timeout=timeout,
        ),
        restarts=RestartCaller(
            Asker(
                settings.value_of(LANDLORD_HOST),
                PlacedFile(landlord_credential_file),
                outbound,
                timeout=timeout,
            )
        ),
        backups=BackupCaller(
            Asker(
                settings.value_of(LANDLORD_HOST),
                PlacedFile(landlord_credential_file),
                outbound,
                timeout=BACKUP_TIMEOUT,
            )
        ),
        migrations=MigrateCaller(
            Asker(
                settings.value_of(LANDLORD_HOST),
                PlacedFile(landlord_credential_file),
                outbound,
                timeout=MIGRATE_TIMEOUT,
            )
        ),
        repositories=members,
        ages=ages_for(settings, token_file, sdk),
        client_ages=client_ages_for(settings, token_file, sdk),
        store=store,
        writer=writer_for(settings, token_file, sdk),
        temporaries=temporaries_for(settings, token_file, sdk),
        model=model_for(settings, client_store_for(settings, token_file, sdk), client, outbound),
    )


def record_engine(
    settings: Settings,
    role: str,
    put_password: Callable[[dict[str, Any]], None],
    *,
    statement_limit: int | None = None,
    database: str | None = None,
) -> Engine:
    """The record's database at the host, port, and database `settings` name, opened as `role`, or
    the `database` given on that server, which only the check on a copy of the record gives,
    with each statement stopped at `statement_limit` seconds, or at the settings' when it's none.
    `put_password` puts the role's password into a connection's parameters as it's opened, so the
    password is in no address, and that connection's alone hold it. Building it reaches nothing."""
    address = URL.create(
        "postgresql",
        username=role,
        host=settings.value_of(RECORD_HOST),
        port=settings.value_of(RECORD_PORT),
        database=database or settings.value_of(RECORD_DATABASE),
    )
    engine = open_engine(
        address.render_as_string(),
        connect_limit=settings.value_of(RECORD_CONNECT_TIME_LIMIT),
        statement_limit=statement_limit or settings.value_of(RECORD_STATEMENT_TIME_LIMIT),
    )

    connections = ConnectionsOffTheLoop(Background())

    @event.listens_for(engine, "do_connect")
    def _with_the_password(dialect, connection_record, arguments, parameters) -> Any:
        def open_one() -> Any:
            with_it = dict(parameters)
            put_password(with_it)
            return dialect.connect(*arguments, **with_it)

        return connections.opened(open_one)

    return engine


# The seconds one send to a model may take: a reply that writes whole files takes minutes.
MODEL_TIMEOUT = 600.0


def model_for(
    settings: Settings, store: SecretStore, client: Client, outbound: Outbound
) -> TalksToAModel:
    """The model station's adapter for the way the settings pick, reading the model's credential
    from `store` at each send (D-170)."""
    secret = ModelSecret(store, client)
    model = settings.value_of(MODEL_NAME)
    if model_way(settings) == CLIENT_KEY:
        prices = Prices(settings.value_of(MODEL_INPUT_PRICE), settings.value_of(MODEL_OUTPUT_PRICE))
        return AnthropicApi(model, prices, secret, outbound, timeout=MODEL_TIMEOUT)
    return ClaudeSubscription(model, secret, timeout=MODEL_TIMEOUT)
