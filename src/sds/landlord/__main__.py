"""Runs the landlord: `python -m sds.landlord`. It reads its settings (`settings`) from its
environment, builds its two vendor adapters over the outbound guard, and serves until stopped. A
start with bad settings is refused: one log line names each, and it exits 2."""

import os
import sys
import time
from collections.abc import Mapping
from datetime import UTC, datetime

from sds.identity_and_secrets.https_sender import https_sender
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.landlord.asks import Landlord
from sds.landlord.coolify import Coolify
from sds.landlord.github_app import GitHubApp
from sds.landlord.logs import log
from sds.landlord.server import landlord_server
from sds.landlord.settings import SettingError, settings_from

# Every address: the shared proxy reaches it over the container's network.
ALL_ADDRESSES = "0.0.0.0"


def main(environment: Mapping[str, str]) -> int:
    try:
        settings = settings_from(environment)
    except SettingError as error:
        log("start refused", settings=list(error.settings))
        return 2
    outbound = Outbound(https_sender(), sleep=time.sleep)
    landlord = Landlord(
        clients=settings.clients,
        hashes=settings.hashes,
        tokens=GitHubApp(
            settings.github_app_id,
            PlacedFile(settings.github_app_key),
            outbound,
            now=lambda: datetime.now(UTC),
        ),
        hosting=Coolify(settings.coolify_host, PlacedFile(settings.coolify_token), outbound),
    )
    server = landlord_server((ALL_ADDRESSES, settings.port), landlord, built_from=settings.commit)
    log("started", port=settings.port, commit=settings.commit)
    with server:
        server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(os.environ))
