"""The reaper's image pass: a migration's image the landlord left with no run, such as one built
just before a restart and before its container was made, is removed, so it never waits on a retry
with the same ask id.

It acts only on an image the landlord labelled as a migration's own and named as `run_image` names
one, its commit label the tag's commit: any other image, labelled or not, is never touched. One
whose run is live in this landlord (`Launches.migrating`), or whose run's container stands, is
left: a live run removes its own, and the reaper removes a left container with its image once it's
past its time limit. Each image is named in a log line before it's removed (rule 25); one whose
remove, or the read of its run's container, fails, or whose client's lock is taken, is logged by
name, and the pass goes on.
"""

from typing import Final

from sds.identity_and_secrets.landlord_deploy import is_a_commit
from sds.landlord.launches import (
    CLIENT_LABEL,
    COMMIT_LABEL,
    KIND_MIGRATION,
    LABEL,
    LOCK_TAKEN,
    Launches,
    is_a_run_name,
)
from sds.landlord.logs import log
from sds.landlord.migrations import run_image
from sds.landlord.vendors import Container, VendorFailed

NO_RUN: Final = "no run owns it"


def reap_left_images(launches: Launches) -> list[str]:
    """Removes each migration's image no run owns; the images removed."""
    docker, removed = launches.docker, []
    for image in docker.labelled_images(LABEL):
        name = _run_of(image)
        if name is None:
            continue
        # The client's lock is the one a migration holds while it claims its name in `migrating`,
        # so a run can't claim this name between the check and the remove.
        with launches.lock_if_free(f"client {image.labels[CLIENT_LABEL]}") as held:
            if not held:
                log(LOCK_TAKEN, name=image.name)
                continue
            try:
                if name in launches.migrating or docker.inspect(name) is not None:
                    continue
                log(f"removing a migration's image: {NO_RUN}", name=image.name)
                docker.remove_image(image.name)
            except VendorFailed as error:
                # Not swallowed: logged by name with a reason that holds no secret, the pass goes
                # on to the next image, and the next pass tries this one again.
                log("a migration's image can't be removed", name=image.name, reason=str(error))
                continue
        removed.append(image.name)
    return removed


def _run_of(image: Container) -> str | None:
    """The name of the run `image` was built for, when the landlord labelled it as a migration's
    with its client, and named it as `run_image` names one; otherwise None."""
    name, _, commit = image.name.partition(":")
    labels = image.labels
    if labels.get(LABEL) != KIND_MIGRATION or labels.get(COMMIT_LABEL) != commit:
        return None
    if not labels.get(CLIENT_LABEL) or not is_a_run_name(name) or not is_a_commit(commit):
        return None
    return name if run_image(name, commit) == image.name else None
