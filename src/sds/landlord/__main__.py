"""Runs the landlord: `python -m sds.landlord`. It reads its settings (`settings`) from its
environment, builds its GitHub, Coolify, and R2 adapters over the outbound guard and its Docker
adapter over Docker's socket, starts the reaper (`reaper`), and serves until stopped. A start with
bad settings is refused: one log line names each, and it exits 2."""

import os
import sys
import threading
import time
from collections.abc import Mapping
from datetime import UTC, datetime

from sds.identity_and_secrets.https_sender import https_sender
from sds.identity_and_secrets.outbound import Outbound, Sender
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.identity_and_secrets.private_hosts import Private
from sds.landlord import vendors
from sds.landlord.asks import Landlord
from sds.landlord.backup_settings import Backups
from sds.landlord.coolify import Coolify
from sds.landlord.docker import Docker
from sds.landlord.github_app import GitHubApp
from sds.landlord.journal import Journal
from sds.landlord.launches import Launches, LaunchSettings
from sds.landlord.logs import log
from sds.landlord.members_code import GitHubCode
from sds.landlord.r2 import R2
from sds.landlord.reaper import reap_every
from sds.landlord.server import landlord_server
from sds.landlord.settings import SettingError, Settings, settings_from

# Every address: the instances reach it over the network it shares with them.
ALL_ADDRESSES = "0.0.0.0"
# The port the instances' outbound guard sends to.
PORT = Private.LANDLORD.port
# The landlord's folder for a dump while it's uploaded, in its state folder.
DUMPS = "dumps"


def main(environment: Mapping[str, str]) -> int:
    try:
        settings = settings_from(environment)
    except SettingError as error:
        log("start refused", settings=list(error.settings))
        return 2
    landlord = landlord_from(settings, https_sender(), Docker(str(settings.docker_socket)))
    stop = threading.Event()
    threading.Thread(target=reap_every, args=(landlord.launches, stop), daemon=True).start()
    server = landlord_server((ALL_ADDRESSES, PORT), landlord, built_from=settings.commit)
    log("started", port=PORT, commit=settings.commit)
    with server:
        server.serve_forever()
    stop.set()
    return 0


def landlord_from(settings: Settings, sender: Sender, docker: vendors.Docker) -> Landlord:
    """The landlord from its settings, reaching GitHub and Coolify through `sender`, under the
    outbound guard, and Docker through `docker`."""
    outbound = Outbound(sender, sleep=time.sleep)
    tokens = GitHubApp(
        settings.github_app_id,
        PlacedFile(settings.github_app_key),
        outbound,
        now=lambda: datetime.now(UTC),
    )
    launches = Launches(
        docker=docker,
        code=GitHubCode(tokens, outbound),
        journal=Journal(settings.state),
        settings=LaunchSettings(
            reserved=settings.launch_range,
            server=settings.server_address,
            probe_port=settings.probe_port,
            probe_image=settings.probe_image,
            read_caps=settings.read_caps,
        ),
        now=lambda: datetime.now(UTC),
    )
    backups = settings.backups
    return Landlord(
        clients=settings.clients,
        hashes=settings.hashes,
        tokens=tokens,
        hosting=Coolify(settings.coolify_host, PlacedFile(settings.coolify_token), outbound),
        launches=launches,
        logs_caps=settings.logs_caps,
        client_names=settings.client_names,
        proxy=settings.proxy,
        backups=None
        if backups is None or settings.r2_host is None
        else Backups(
            storage=R2(settings.r2_host, outbound, now=lambda: datetime.now(UTC)),
            settings=backups,
            dumps=settings.state / DUMPS,
        ),
        migrations=settings.migrations,
    )


if __name__ == "__main__":
    sys.exit(main(os.environ))
