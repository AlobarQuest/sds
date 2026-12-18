"""Starting a launch (D-163), as `landlord_launch` states the ask.

The repository must be on the asking client's list, or the start is the one refusal (rule 18). A
start that stands answers that launch again; one that has ended, by a remove or its time limit, is
gone (410), and never started again (rule 21). A new start must fit the client's share (D-155): the
new one's limits, with what the client already uses (`created`), within the share the list gives.
One that would pass it, or a client with no share listed, is couldn't check, with the reason
logged.

A new launch is a container from the image, pinned by its digest (rule 33), with no secret and
the limits asked, on a network of its own that the firewall's probe has checked (D-161), with a
copy of the member's code at the commit put in its folder for the member's copy. Its command
sleeps for the time limit, so a launch the landlord can't remove still stops then; the reaper
removes it. A failure part way removes what was made, and is couldn't check.

A start the landlord stopped part way, by a restart or a failure, before any step was done, is
made again. A launch with a step done whose container stopped, or went, is never made again: a new
copy would undo what its steps did, which its record says were done (rule 21). One whose container
stopped is couldn't check, its record and container left as they are until its time limit, when
the reaper removes it. One whose container went is gone (410): its record is kept, steps and all,
and marked ended.
"""

import io
import tarfile
from datetime import datetime, timedelta
from typing import Final

from sds.identity_and_secrets.landlord_launch import (
    ENDED_STATUS,
    LAUNCH_KEY,
    START_STATUS,
    StartAsk,
)
from sds.identity_and_secrets.landlord_replies import EXPIRES_AT
from sds.landlord.answers import Answer, couldnt_check, refused
from sds.landlord.clients import Client, Repository
from sds.landlord.created import is_over_share
from sds.landlord.journal import ENDED, STEPS
from sds.landlord.launch_network import open_network
from sds.landlord.launches import (
    CLIENT_LABEL,
    COMMIT_LABEL,
    CPU_LABEL,
    ENDED_OR_EXPIRED,
    EXPIRES_LABEL,
    KIND_LAUNCH,
    LABEL,
    MEMBERS_COPY,
    MEMORY_LABEL,
    NUMBER_LABEL,
    REPOSITORY_LABEL,
    ROUND_LABEL,
    WORK_LABEL,
    Launches,
    expiry_of,
    is_a_launch_of,
    is_expired,
    launch_name,
    new_record,
    remove_launch,
)
from sds.landlord.logs import log
from sds.landlord.members_code import SYMLINK_MODE
from sds.landlord.vendors import NewContainer, VendorFailed

STOPPED: Final = "the launch stopped after a step was done, so it can't be made again"


def start(launches: Launches, client_name: str, client: Client, ask: StartAsk) -> Answer:
    repository = client.repositories.get(ask.repository)
    if repository is None:
        return refused(ask.repository)
    launch = launch_name(client_name, ask.names())
    with launches.lock(launch):
        container = launches.docker.inspect(launch)
        if container is not None and not is_a_launch_of(container, client_name):
            # Never the landlord's for this client, so nothing here touches it.
            return couldnt_check(launch, "a container that isn't this client's launch has its name")
        record = launches.journal.read(launch)
        ended = record is not None and record.get(ENDED) is True
        if container is not None:
            expiry = expiry_of(container)
            if ended or expiry is None or is_expired(container, launches.now()):
                remove_launch(launches, container, ENDED_OR_EXPIRED)
                return Answer(ENDED_STATUS, ask.names(), launch)
            if container.running:
                return _started(launch, ask, expiry)
        if ended:
            return Answer(ENDED_STATUS, ask.names(), launch)
        if record is not None and record.get(STEPS):
            return _not_made_again(launches, launch, record, ask, gone=container is None)
        # One client's starts take turns, so two at once can't each fit the share alone.
        with launches.lock(f"client {client_name}"):
            over = _over_share(launches, client_name, client, ask)
            if over is not None:
                return couldnt_check(launch, over)
            if record is None:
                launches.journal.write(launch, new_record(client_name))
            else:
                # A start the landlord stopped part way, by a restart, may have left its container
                # or its network, not yet running; each is the launch's own, by its name. Its
                # record, with no step done, is kept.
                log("removing what a start left part way", name=launch)
                launches.docker.remove_container(launch)
                launches.docker.remove_network(launch)
            return _new(launches, launch, client_name, repository, ask)


def _not_made_again(
    launches: Launches, launch: str, record: dict[str, object], ask: StartAsk, *, gone: bool
) -> Answer:
    """The answer for a launch with a step done that isn't running: gone, its record kept and
    marked ended, when its container went; couldn't check, all left as it is, when it stopped."""
    if not gone:
        return couldnt_check(launch, STOPPED)
    launches.journal.write(launch, record | {ENDED: True})
    return Answer(ENDED_STATUS, ask.names(), launch)


def _started(launch: str, ask: StartAsk, expiry: datetime) -> Answer:
    body = {LAUNCH_KEY: launch, **ask.names(), EXPIRES_AT: expiry.isoformat()}
    return Answer(START_STATUS, body, launch)


def _over_share(launches: Launches, name: str, client: Client, ask: StartAsk) -> str | None:
    if client.share is None:
        return "the client's list gives it no share of the server"
    if is_over_share(launches, name, client.share, ask.cpu_millicores, ask.memory_mib):
        return "the start would pass the client's share of the server"
    return None


def _labels(client: str, ask: StartAsk, expiry: datetime) -> dict[str, str]:
    return {
        LABEL: KIND_LAUNCH,
        CLIENT_LABEL: client,
        WORK_LABEL: ask.work,
        ROUND_LABEL: str(ask.round),
        NUMBER_LABEL: str(ask.number),
        REPOSITORY_LABEL: ask.repository,
        COMMIT_LABEL: ask.commit,
        CPU_LABEL: str(ask.cpu_millicores),
        MEMORY_LABEL: str(ask.memory_mib),
        EXPIRES_LABEL: expiry.isoformat(),
    }


def _new(
    launches: Launches, launch: str, client: str, repository: Repository, ask: StartAsk
) -> Answer:
    docker, limit = launches.docker, timedelta(seconds=ask.time_limit_s)
    try:
        copy = members_copy(launches, repository, ask.commit)
        docker.ensure_image(ask.image)
        unprobed = open_network(launches, launch, _labels(client, ask, launches.now() + limit))
        if unprobed is not None:
            return couldnt_check(launch, unprobed)
        # The time limit runs from here, once the slow steps are done.
        expiry = launches.now() + limit
        new = NewContainer(
            image=ask.image,
            command=("sleep", str(ask.time_limit_s)),
            labels=_labels(client, ask, expiry),
            network=launch,
            cpu_millicores=ask.cpu_millicores,
            memory_mib=ask.memory_mib,
            folder=MEMBERS_COPY,
        )
        docker.create_container(launch, new)
        docker.put_archive(launch, "/", copy)
        docker.start(launch)
    except VendorFailed as error:
        docker.remove_container(launch)
        docker.remove_network(launch)
        return couldnt_check(launch, str(error))
    return _started(launch, ask, expiry)


def members_copy(launches: Launches, repository: Repository, commit: str) -> bytes:
    """A tar of the commit's files under the member's copy's folder."""
    tree = launches.code.tree(repository, commit)
    contents = launches.code.contents(repository, [entry.blob for entry in tree.values()])
    copied = io.BytesIO()
    folder = MEMBERS_COPY.lstrip("/")
    with tarfile.open(fileobj=copied, mode="w", format=tarfile.PAX_FORMAT) as tar:
        tar.addfile(_folder(folder))
        for path, entry in sorted(tree.items()):
            member = tarfile.TarInfo(f"{folder}/{path}")
            content = contents[entry.blob]
            if entry.mode == SYMLINK_MODE:
                target = content.decode("utf-8", "surrogateescape")
                member.type, member.linkname = tarfile.SYMTYPE, target
                tar.addfile(member)
            else:
                member.mode, member.size = (
                    (0o755 if entry.mode == "100755" else 0o644),
                    len(content),
                )
                tar.addfile(member, io.BytesIO(content))
    return copied.getvalue()


def _folder(name: str) -> tarfile.TarInfo:
    folder = tarfile.TarInfo(name)
    folder.type, folder.mode = tarfile.DIRTYPE, 0o755
    return folder
