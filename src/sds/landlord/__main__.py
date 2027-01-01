"""Runs the landlord: `python -m sds.landlord`. It reads its settings (`settings`) from its
environment, builds its GitHub, Coolify, and R2 adapters over the outbound guard and its Docker
adapter over Docker's socket, starts its schedules (`schedules`), and serves until stopped. A
start with bad settings is refused: one log line names each, and it exits 2."""

import os
import sys
import threading
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from functools import partial

from sds.identity_and_secrets.https_sender import https_sender
from sds.identity_and_secrets.outbound import Outbound, Sender
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.identity_and_secrets.private_hosts import Private
from sds.landlord import vendors
from sds.landlord.approved_releases import ApprovedReleases
from sds.landlord.asks import Landlord
from sds.landlord.backup_settings import Backups
from sds.landlord.client_list import ClientList
from sds.landlord.coolify import Coolify
from sds.landlord.coolify_version import READ_EVERY_S, CoolifysVersion
from sds.landlord.docker_events import started_containers
from sds.landlord.docker_input import DockerWithInput
from sds.landlord.docker_ping import ping
from sds.landlord.github_app import GitHubApp
from sds.landlord.health_checks import COOLIFY, DOCKER, Asked, HealthChecks, Reaped, free_disk
from sds.landlord.heartbeat import Heartbeat
from sds.landlord.hold_moves import LOOK_EVERY_S, MoveHolder
from sds.landlord.journal import Journal
from sds.landlord.launch_network import PROBE_EVERY_S, probe_on_schedule
from sds.landlord.launches import Launches, LaunchSettings, Target
from sds.landlord.logs import log
from sds.landlord.members_code import GitHubCode
from sds.landlord.proxy_networks import HOLD_EVERY_S, hold_everywhere
from sds.landlord.proxy_off import ProxyOff
from sds.landlord.r2 import R2
from sds.landlord.readiness import health_of
from sds.landlord.reaper import reap_every
from sds.landlord.release_note import RELEASE_NOTE
from sds.landlord.running_parts import running_parts
from sds.landlord.running_release import CHECK_EVERY_S, RunningRelease
from sds.landlord.schedule import every
from sds.landlord.server import landlord_server
from sds.landlord.settings import SettingError, Settings, settings_from
from sds.landlord.state_copy import COPY_EVERY_S, StateCopies
from sds.landlord.state_files import StateFiles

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
    landlord = landlord_from(settings, https_sender(), DockerWithInput(str(settings.docker_socket)))
    stop = threading.Event()
    for schedule in schedules(settings, landlord, stop):
        threading.Thread(target=schedule, daemon=True).start()
    server = landlord_server((ALL_ADDRESSES, PORT), landlord, built_from=settings.commit)
    log("started", port=PORT, commit=settings.commit)
    with server:
        server.serve_forever()
    stop.set()
    return 0


def schedules(
    settings: Settings, landlord: Landlord, stop: threading.Event
) -> tuple[Callable[[], None], ...]:
    """What the landlord does beside its asks, each until `stop` is set: the time limit's reaper,
    the firewall's probe, the proxy's place on and off each client's networks, the hold of the
    networks each takeover's move names, the read of Coolify's version until it's a tested one, the
    asks of whether Docker and Coolify reply, the check of the running release, the heartbeat, and,
    when backups are set, the copy of its own state. Each has a thread of its own, so none waits for
    a vendor another asks."""
    launches, checks = landlord.launches, landlord.checks
    probes = partial(probe_on_schedule, launches)
    holds = partial(hold_everywhere, launches.docker, settings.proxy, landlord.clients)
    takes_off = landlord.proxy_off.take_off
    version = landlord.coolifys_version.look_on_schedule
    moves = landlord.moves.hold_on_schedule
    release = landlord.running_release.check_on_schedule
    asks, beats = settings.check_seconds, settings.heartbeat_seconds

    def beat() -> None:
        landlord.heartbeat.beat(health_of(landlord))

    copies = landlord.state_copies
    failed = "a copy of the landlord's state failed"
    copying = (
        ()
        if copies is None
        else (partial(every, COPY_EVERY_S, stop, failed, copies.copy_when_due),)
    )
    return (
        *copying,
        partial(reap_every, launches, landlord.hosting, stop, checks.reaper.finished),
        partial(every, PROBE_EVERY_S, stop, "a pass of the firewall's probe failed", probes),
        partial(
            every, HOLD_EVERY_S, stop, "a pass over the proxy's networks failed", takes_off, holds
        ),
        partial(every, LOOK_EVERY_S, stop, "a hold of the moves' networks failed", moves),
        partial(every, READ_EVERY_S, stop, "a read of Coolify's version failed", version),
        partial(every, asks, stop, "an ask of Docker failed", checks.docker.ask_on_schedule),
        partial(every, asks, stop, "an ask of Coolify failed", checks.coolify.ask_on_schedule),
        partial(every, CHECK_EVERY_S, stop, "a check of the running release failed", release),
        partial(every, beats, stop, "a heartbeat failed", beat),
    )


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
    journal = Journal(settings.state)
    launches = Launches(
        docker=docker,
        code=GitHubCode(tokens, outbound),
        journal=journal,
        settings=LaunchSettings(
            launch_range=settings.launch_range,
            server=settings.server_address,
            probe_port=settings.probe_port,
            published_port=settings.published_port,
            private_target=Target(settings.private_address, settings.private_port),
            dns=settings.launch_dns,
            probe_image=settings.probe_image,
            launch_images=settings.launch_images,
            read_caps=settings.read_caps,
        ),
        now=lambda: datetime.now(UTC),
    )
    hosting = Coolify(settings.coolify_host, PlacedFile(settings.coolify_token), outbound)
    backups = _backups_from(settings, outbound)
    clients = ClientList(settings.clients, settings.state, journal, settings.served_here)
    return Landlord(
        clients=clients,
        hashes=settings.hashes,
        tokens=tokens,
        hosting=hosting,
        coolifys_version=CoolifysVersion(hosting.version),
        launches=launches,
        logs_caps=settings.logs_caps,
        served_here=settings.served_here,
        checks=HealthChecks(
            docker=Asked(DOCKER, partial(ping, settings.docker_socket), settings.stale_seconds),
            coolify=Asked(COOLIFY, hosting.version, settings.stale_seconds),
            reaper=Reaped(settings.reaper_seconds),
            disk=partial(free_disk, settings.state, settings.disk_free_mib),
        ),
        heartbeat=Heartbeat(PlacedFile(settings.heartbeat_file), outbound),
        running_release=RunningRelease(
            ApprovedReleases(settings.releases_address, outbound),
            partial(running_parts, docker, clients, journal),
            settings.state / RELEASE_NOTE,
            timedelta(seconds=settings.release_limit_seconds),
            Heartbeat(
                PlacedFile(settings.release_heartbeat_file), outbound, heartbeat="running release"
            ),
            launches.now,
        ),
        moves=MoveHolder(
            settings.state,
            clients,
            launches,
            partial(started_containers, str(settings.docker_socket)),
        ),
        proxy_off=ProxyOff(docker, settings.proxy, clients),
        backups=backups,
        migrations=settings.migrations,
        state_copies=None
        if backups is None
        else StateCopies(_state_files(settings, backups), backups, launches),
        credential_age=timedelta(days=settings.credential_age_days),
    )


def _backups_from(settings: Settings, outbound: Outbound) -> Backups | None:
    if settings.backups is None or settings.r2_host is None:
        return None
    return Backups(
        storage=R2(settings.r2_host, outbound, now=lambda: datetime.now(UTC)),
        settings=settings.backups,
        dumps=settings.state / DUMPS,
    )


def _state_files(settings: Settings, backups: Backups) -> StateFiles:
    placed = {
        settings.github_app_key,
        settings.coolify_token,
        settings.heartbeat_file,
        settings.release_heartbeat_file,
    }
    return StateFiles(
        state=settings.state,
        clients=settings.clients,
        hashes=settings.hashes,
        buckets=backups.settings.buckets,
        dumps=backups.dumps,
        secrets=frozenset(placed),
    )


if __name__ == "__main__":
    sys.exit(main(os.environ))
