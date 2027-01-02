"""The images of the apps the landlord builds itself (`app_sources`): built once for each commit,
run by the hosting, and a few kept to go back to.

- One image for each app and commit, named by `app_sources` and tagged with the full
  commit. It's built (`image_builds`) only when Docker doesn't have it, so the migration before a
  deploy, the deploy, the same ask asked again, and a deploy of an earlier commit whose image is
  kept all use the one build. One that's gone is built again.
- What needs BuildKit is refused before anything is built or changed (`classic_builder`), as a build
  that failed is, and the log line says why. A Dockerfile that can't be judged is couldn't check.
- Everything done for one app takes turns, so an ask made while another builds waits, and finds the
  image. The last commit asked for is the one that's deployed. An ask has its place in the order
  from when it came in, and counts once the checks before its build pass: so one held up in a check,
  or left waiting by a caller that gave up, never puts back what a newer one deployed, and is
  couldn't check, and one that's refused there replaces nothing. An earlier commit asked for later
  is a newer ask, so it's deployed.
- Before anything is built or changed, the hosting has to name the landlord's own image for the app,
  whatever its tag, and to have its health check of the app on. Without the first it would start
  other code with the app's settings, and without the second it wouldn't wait for the new version.
  Either one otherwise, or unread, is couldn't check, and is for a person to put right (rule 30).
- A deployment of the app that's under way, whoever asked for it and for whichever commit, is waited
  for before anything is named or started, and what runs is judged after it. So a start whose reply
  was lost, or one from before a restart of the landlord, is never asked for twice (rule 21).
- A deploy then names the image in the hosting, reads the whole name back, and has it started. It's
  started only once every running container of the app's has the built image's id and is healthy by
  its health check, and no deployment of it is under way; otherwise it's couldn't check (rule 9).
  The two waits take `RUNS_WITHIN_S` seconds together at most. Coolify leaves the version before
  running until the new one passes its check (`coolify`). An image that runs already is started with
  nothing built or restarted, once it's healthy, and is only named again if the hosting names
  another of the app's.
- The reaper keeps each app's newest `KEPT_IMAGES`. It removes an older one only when no container
  uses it, the hosting doesn't name it, and nothing is being done for the app or its client.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Final

from sds.checks.classic_builder import classic_build
from sds.checks.result import Answer
from sds.landlord.app_sources import OwnApp, own_apps
from sds.landlord.app_standing import containers_of
from sds.landlord.clients import Client, Repository
from sds.landlord.docker_moving import HEALTHY
from sds.landlord.image_builds import Build, build_image, claimed, remove_named, text_in
from sds.landlord.launches import (
    CLIENT_LABEL,
    COMMIT_LABEL,
    KIND_APP_BUILD,
    LABEL,
    LOCK_TAKEN,
    Launches,
)
from sds.landlord.logs import log
from sds.landlord.members_code import commit_tar
from sds.landlord.pace import Pace
from sds.landlord.settings import MigrationSettings
from sds.landlord.take_over_run import CouldntCheck
from sds.landlord.vendors import BuildFailed, Container, Docker, Hosting, VendorFailed

# An app's image's labels. A container has its image's labels, so none of them is `LABEL`, which
# says a container is the landlord's own.
IMAGE_LABEL: Final = f"{LABEL}.app-image"
BUILT_AT_LABEL: Final = f"{LABEL}.built-at"
# How many of an app's newest images are kept: the one that runs, and two to go back to.
KEPT_IMAGES: Final = 3
# How long a deploy waits in all: for a deployment under way to end, and for the built image to run.
RUNS_WITHIN_S: Final = 300.0
WHOSE: Final = "an app's"
NOT_PLAIN: Final = "the commit holds no Dockerfile that's a plain file of text"
ANOTHER_ASKED: Final = "another commit was asked for since, so this one isn't deployed"
GONE: Final = "the image isn't there after its build"
ANOTHER_NAME: Final = "the hosting names another image for the app than the landlord's own"
NOT_NAMED: Final = "the hosting doesn't name the commit's image after it was named"
# What Docker says of a container that nothing checks the health of.
NO_HEALTH: Final = frozenset({"", "none"})
UNCHECKED: Final = (
    "the app's container gives no health, as one started with its health check off: restart the app"
)
CHECK_OFF: Final = "the app's health check is off in the hosting (health_check_enabled)"


def deploy_own(
    launches: Launches,
    hosting: Hosting,
    limits: MigrationSettings,
    client: Client,
    own: OwnApp,
    repository: Repository,
    commit: str,
    pace: Pace,
    place: int,
) -> None:
    """Has the app run the commit's image, built here if it isn't there, or raises `VendorFailed`:
    `BuildFailed` for a build that failed or can't be done. `place` is the ask's, from when it came
    in (`Launches.next_place`)."""
    _count(launches, own, commit, place)
    with launches.lock(_turns(own)):
        _check_still_asked_for(launches, own, commit)
        _check_the_hosting(hosting, own)
        built = launches.docker.image_id(own.image(commit))
        if built is None:
            with claimed(launches, own.build, own.client, client, limits):
                built = _built(launches, limits, own, repository, commit)
        ends = pace.now() + RUNS_WITHIN_S
        try:
            pace.until(lambda: _why_under_way(hosting, own), RUNS_WITHIN_S)
            _check_still_asked_for(launches, own, commit)
            _name_and_start(launches.docker, hosting, own, commit, built)
            left = max(ends - pace.now(), 0.0)
            pace.until(lambda: _why_not_well(launches.docker, hosting, own, built), left)
        except CouldntCheck as error:
            raise VendorFailed(str(error)) from None


def check_its_name(hosting: Hosting, own: OwnApp) -> str:
    """The image the hosting names for the app, tag and all; `VendorFailed` unless it's one of the
    landlord's own for it, whatever the tag."""
    named = hosting.app_image(own.uuid)
    if named.rpartition(":")[0] != own.image_name:
        raise VendorFailed(ANOTHER_NAME)
    return named


def _check_the_hosting(hosting: Hosting, own: OwnApp) -> str:
    """The image the hosting names for the app; `VendorFailed` unless a start there would run the
    landlord's own image, and wait until it's healthy."""
    named = check_its_name(hosting, own)
    if hosting.app_setup(own.uuid).health is None:
        raise VendorFailed(CHECK_OFF)
    return named


def _name_and_start(docker: Docker, hosting: Hosting, own: OwnApp, commit: str, built: str) -> None:
    """Has the hosting name the commit's image, and start it unless the app runs it already."""
    image, runs_already = own.image(commit), _why_not_running(docker, own, built) is None
    # Read again, since a build and a wait can come between, in which a person can change it.
    if _check_the_hosting(hosting, own) != image or not runs_already:
        name_it(hosting, own, commit)
    if not runs_already:
        hosting.start(own.uuid)


def name_it(hosting: Hosting, own: OwnApp, commit: str) -> None:
    """Has the hosting name the commit's image for the app, and reads the whole name back."""
    hosting.name_image(own.uuid, commit)
    if hosting.app_image(own.uuid) != own.image(commit):
        raise VendorFailed(NOT_NAMED)


@contextmanager
def image_for_a_run(
    launches: Launches, limits: MigrationSettings, own: OwnApp, repository: Repository, commit: str
) -> Iterator[str]:
    """The commit's image, built here if it isn't there, for a migration that holds its limits of
    the share already. The app's turn is held until the run's container is made from it."""
    with launches.lock(_turns(own)):
        if launches.docker.image_id(own.image(commit)) is None:
            # Marks the build's network as in use, under the lock that the reaper takes before it
            # removes one. Its limits are the migration's own.
            with launches.lock(f"client {own.client}"):
                launches.migrating[own.build] = (own.client, 0, 0)
            try:
                _built(launches, limits, own, repository, commit)
            finally:
                launches.migrating.pop(own.build, None)
        yield own.image(commit)


def _turns(own: OwnApp) -> str:
    """The lock that all done for one app takes. One that also takes its client's takes this one
    first."""
    return f"image {own.build}"


def _count(launches: Launches, own: OwnApp, commit: str, place: int) -> None:
    """Makes the ask the app's newest, unless one that came in after it is that already."""
    with launches.lock(f"newest {own.build}"):
        newest = launches.asked_for.get(own.build)
        if newest is None or newest[0] < place:
            launches.asked_for[own.build] = place, commit


def _check_still_asked_for(launches: Launches, own: OwnApp, commit: str) -> None:
    newest = launches.asked_for.get(own.build)
    if newest is None or newest[1] != commit:
        raise VendorFailed(ANOTHER_ASKED)


def _built(
    launches: Launches, limits: MigrationSettings, own: OwnApp, repository: Repository, commit: str
) -> str:
    """Builds the commit's image; its id."""
    context = commit_tar(launches.code, repository, commit, under=own.source.folder)
    dockerfile_that_builds(own, context)
    image, labels = own.image(commit), {CLIENT_LABEL: own.client, COMMIT_LABEL: commit}
    build = Build(
        whose=WHOSE,
        name=own.build,
        network_labels={LABEL: KIND_APP_BUILD, **labels},
        image=image,
        labels={IMAGE_LABEL: own.build, **labels, BUILT_AT_LABEL: launches.now().isoformat()},
        context=context,
        dockerfile=own.source.dockerfile,
    )
    build_image(launches, limits, build)
    built = launches.docker.image_id(image)
    if built is None:
        raise VendorFailed(GONE)
    return built


def dockerfile_that_builds(own: OwnApp, context: bytes) -> str:
    """The text of the app's Dockerfile in `context`, a tar of its folder; `BuildFailed` for one
    that can't be built here, and `VendorFailed` for one that can't be judged."""
    text = text_in(context, own.source.dockerfile)
    if text is None:
        raise VendorFailed(NOT_PLAIN)
    judged = classic_build(text)
    if judged.answer is Answer.PASSED:
        return text
    if judged.answer is Answer.COULDNT_CHECK:
        raise VendorFailed(judged.reason)
    log("the app's Dockerfile can't be built here", name=own.resource, reason=judged.reason)
    raise BuildFailed(judged.reason)


def _why_not_running(docker: Docker, own: OwnApp, built: str) -> str | None:
    """Why the image of the id `built` isn't what the app runs, or None when it is."""
    return _why_others_run(_running(docker, own), built)


def _running(docker: Docker, own: OwnApp) -> list[Container]:
    return [each for each in containers_of(docker, own.uuid) if each.running]


def _why_others_run(running: list[Container], built: str) -> str | None:
    if not running:
        return "the app has no running container"
    if any(each.image_id != built for each in running):
        return "the app runs another image than the one built"
    return None


def _why_under_way(hosting: Hosting, own: OwnApp) -> str | None:
    if hosting.deployments(own.uuid).under_way:
        return "a deployment of the app is still under way"
    return None


def _why_not_well(docker: Docker, hosting: Hosting, own: OwnApp, built: str) -> str | None:
    """Why the app doesn't run the image of the id `built` well, or None when it does. A container
    that gives no health isn't well: the hosting's check gives each one its own."""
    # Listed once: one that goes, or that another takes the place of, meanwhile isn't well.
    running = _running(docker, own)
    if why := _why_others_run(running, built):
        return why
    for each in running:
        found = docker.inspect(each.id)
        if found is None or not found.running:
            return "the app's container stopped while it was looked at"
        if found.health in NO_HEALTH:
            return UNCHECKED
        if found.health != HEALTHY:
            return "the app's container isn't healthy"
    return _why_under_way(hosting, own)


def reap_app_images(launches: Launches, hosting: Hosting) -> list[str]:
    """Removes each app's images past its newest `KEPT_IMAGES` that nothing uses; the images
    removed."""
    images = launches.docker.labelled_images(IMAGE_LABEL)
    removed = []
    for own in own_apps(launches.journal):
        older = _older(own, images)
        if not older:
            continue
        # Neither lock is waited for, so no ask holds up the pass. An ask made meanwhile waits for
        # the few reads and removes below.
        with (
            launches.lock_if_free(f"client {own.client}") as its_clients,
            launches.lock_if_free(_turns(own)) as its_turn,
        ):
            live = any(client == own.client for client, *_ in list(launches.migrating.values()))
            if not its_clients or not its_turn or live:
                log(LOCK_TAKEN, name=own.build)
                continue
            removed += _reap(launches.docker, hosting, own, older)
    return removed


def _older(own: OwnApp, images: list[Container]) -> list[str]:
    """The app's images past the newest `KEPT_IMAGES`, by when the landlord built each. One that
    doesn't say when isn't taken as old."""
    dated = []
    for each in images:
        if each.name != own.image(each.labels.get(COMMIT_LABEL, "")):
            continue
        try:
            built_at = datetime.fromisoformat(each.labels.get(BUILT_AT_LABEL, "")).timestamp()
        except ValueError:
            # Not swallowed: logged by name, and the image is left.
            log("when an app's image was built can't be read, so it's left", name=each.name)
            continue
        dated.append((built_at, each.name))
    return [name for _, name in sorted(dated, reverse=True)[KEPT_IMAGES:]]


def _reap(docker: Docker, hosting: Hosting, own: OwnApp, older: list[str]) -> list[str]:
    try:
        named = hosting.app_image(own.uuid)
        unused = [each for each in older if each != named and not docker.is_image_used(each)]
    except VendorFailed as error:
        # Not swallowed: logged by name, none of the app's is removed, and the next pass tries
        # again.
        log("whether an app's images are in use can't be read", name=own.build, reason=str(error))
        return []

    def remove(image: str) -> None:
        docker.remove_image(image, used=False)

    why = f"the app has {KEPT_IMAGES} newer"
    return [each for each in unused if remove_named(remove, f"{WHOSE} image", each, why)]
