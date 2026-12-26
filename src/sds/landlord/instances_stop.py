"""The Warden's stop of one client (rule 35), as the landlord's commands read it: the file its
instance acts by (`sds.instance.wardens_stop`), in the instance's container. Only `clear` lets a
command act. A stop that can't be read, an instance that isn't running among them, counts as set."""

from sds.instance.places import WARDENS_STOP_FILE
from sds.instance.wardens_stop import is_clear
from sds.landlord.clients import instances_container
from sds.landlord.place_secret import file_in
from sds.landlord.vendors import Docker, VendorFailed


def why_stopped(docker: Docker, client: str) -> str | None:
    """Why nothing more may be done for `client` now, or None while its stop is clear."""
    container = instances_container(client)
    try:
        found = docker.inspect(container)
        if found is None or not found.running:
            return _unread("its instance isn't running")
        given = file_in(docker, container, str(WARDENS_STOP_FILE))
    except VendorFailed as error:
        # Not swallowed: said, and taken as set.
        return _unread(str(error))
    if given is None:
        return _unread("its instance has none")
    return None if is_clear(given) else "the Warden's stop is set for the client"


def _unread(why: str) -> str:
    return f"the Warden's stop can't be read, so it counts as set: {why}"
