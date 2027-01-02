"""The Coolify adapter: deploy one application at one commit, set one variable on one application,
create one application or database, restart one application, read one application's or database's
logs, name the image one application runs, and read one database's engine and its host, through
Coolify's API with its token, read where it's placed at each ask (D-168's shape, `placed_file`).
Each ask reaches the one resource named (rule 25), and each reply is checked before use (rule 30).

- A deploy of an application Coolify builds pins it to the commit (`PATCH
  /api/v1/applications/{uuid}` with `git_commit_sha`, answered `200` with the same uuid), then
  starts it (`POST /api/v1/deploy?uuid=...`, answered `200` with a deployment for that uuid; Coolify
  4.7.13 answers a `GET` there `405`). A pin that fails starts nothing. Two deploys of one
  application take turns, so neither starts the other's commit. Asking again pins the same commit
  and starts it again (rule 21).
- An application that runs the landlord's image has the image named first, with the same `PATCH`:
  its `docker_registry_image_tag` and its `git_commit_sha`, both the commit, since Coolify gives
  the second to the container as `SOURCE_COMMIT`. Its start is the deploy's own `POST`, alone. The
  image it names is its `docker_registry_image_name` and `docker_registry_image_tag`, from
  `GET /api/v1/applications/{uuid}`, for one whose `build_pack` is `dockerimage`.
- A set creates the variable or updates it (`PATCH /api/v1/applications/{uuid}/envs/bulk` with the
  one variable, answered `201` with a list that holds it), so asking again is safe and the last
  set stands (rule 21).
- A create posts one new resource in the client's project, environment, server, and destination,
  under the landlord's name for it, with its CPU and memory limits, and gives back the uuid Coolify
  answers with: a member's application, which runs the image the landlord builds (`POST
  /api/v1/applications/dockerimage`, answered `201`), its tag `NOT_BUILT` until its first deploy,
  not started, with `is_auto_deploy_enabled` false, so no push deploys it, and with
  `health_check_enabled` true, so Coolify stops the container before only once the new one passes
  its check, a request for `/` from inside the container in place of any the image has (rule 9); a
  Postgres database (`POST /api/v1/databases/postgresql`, answered `201`), started; and a Change
  Manager, an application from an image too, its digest's hex given as the image's tag, which
  Coolify reads as a digest: it refuses a tag that holds a colon, started. An application is served
  at its domains, each as `https://<host>` in `domains`, with `is_force_https_enabled`, so Coolify's
  proxy serves it over HTTPS and redirects plain HTTP there; Coolify neither makes up a domain
  (`autogenerate_domain`) nor takes one another resource holds (`force_domain_override`). A client's
  Change Manager is given its proxy labels here (`_limited`), since Coolify's own have no rate
  limit: each address may send `REQUESTS_A_MINUTE`, with a burst of `REQUESTS_AT_ONCE`, and past
  that Coolify's Traefik proxy answers 429. They stand in place of Coolify's, so they serve the
  domains over HTTPS and redirect plain HTTP too, and a change of its domains needs them written
  again. An application gets its host entries in its `custom_docker_run_options`, one `--add-host
  <name>:<address>` each, which Coolify gives its container as Compose's `extra_hosts`; no create
  endpoint takes them as a field of their own. These endpoints are Coolify's documented API, not yet
  run against a real Coolify in a proof that `docs/operations/proofs.md` holds. Coolify's POST isn't
  safe to send twice, so the guard never does, and the asks keep a create from being asked twice
  (`create_asks`). A create Coolify refuses outright, answering one of `NOTHING_MADE`, or one never
  sent, raises `NothingMade`: it made nothing. Any other failure may have made the resource.
- A resource is found by its name in one project's environment, the client's own
  (`GET /api/v1/projects/{uuid}/{environment}`, answered `200` with the environment, its
  `applications` and `postgresqls` each a list of each one's `uuid` and `name`), so a create left
  unfinished can be finished with the client's own resource alone (rule 18). This is Coolify's
  documented API, not yet run in a proof there either.
- A restart asks Coolify to restart the application (`POST /api/v1/applications/{uuid}/restart`,
  answered `200` with the `deployment_uuid` of the restart it queued). The guard never sends it
  twice, and the restart ask keeps one ask from restarting twice (`hosting_asks`).
- Logs are the last lines of the application's or the database's container
  (`GET /api/v1/applications/{uuid}/logs` or `GET /api/v1/databases/{uuid}/logs`, with `lines`,
  answered `200` with `{"logs": "<text>"}`). Coolify's token needs its `read:sensitive` ability
  for these. The text goes back to the ask alone, never into a reason.
- A database's engine is its `database_type` (`GET /api/v1/databases/{uuid}`, answered `200`),
  such as `standalone-postgresql`.
- A database's host is the one in its `internal_db_url`, from the same endpoint: the address a
  container on its network reaches it at, whose password Coolify's token needs its
  `read:sensitive` ability for. Only the host is kept.
- An application's branch is where it's deployed from (`GET /api/v1/applications/{uuid}`, answered
  `200`): its `git_repository`, as `owner/name`, and its `git_branch`, a name git allows.
- An application's source is where it's built from, from the same one read: its branch, its
  `base_directory`, and its `dockerfile_location` in that folder, for an application whose
  `build_pack` is `dockerfile`.
- Whether a push deploys an application is `is_auto_deploy_enabled` in the `settings` of the same
  read, as Coolify 4.7.13's source gives it.
- An application's settings are its variables (`GET /api/v1/applications/{uuid}/envs`, answered
  `200` with a list of each one's `key`, `value`, and `real_value`, the value with Coolify's
  references resolved, used when it's given as text): each one its running container has, so not a
  preview's, and not one marked as for the build alone. Coolify's token needs its `read:sensitive`
  ability for the values. They go to the migration's container alone, never into a reason.
- What a takeover lists of an application (`coolify_replies` checks each): its name and domains,
  from the same one read; its storage (`GET /api/v1/applications/{uuid}/storages`); the networks and
  servers it runs on (`GET /api/v1/applications/{uuid}/destinations`); and every variable but a
  preview's, from its `envs`. Each is answered `200`.
- A move to the landlord's build (`move_build`, `coolify_copies`) reads what its new application is
  given, from the application and its scheduled tasks (`GET /api/v1/applications/{uuid}/
  scheduled-tasks`), and every variable with its flags, from its `envs`. It sets the settings with
  one `PATCH` and the variables with one `envs/bulk`, and the caller reads both back.
- Its domains are `domains` in a `PATCH`, which changes what the next start's proxy labels say and
  leaves the running container as it is. Coolify answers `409`, with each resource that holds one of
  them in `conflicts`, and changes nothing. They're asked for again with `force_domain_override`
  only when every one of those is the application that the caller names, so that both hold them for
  a while, and never when it's another's (rule 18). They're read back, since Coolify ignores them on
  a server whose proxy is off.
- Whether Coolify still has an application is the same one read: `200` with its uuid, or `404` with
  the message that Coolify gives for an application it doesn't have, as one that was deleted. Any
  other reply says neither, a `404` of the proxy's among them, as when Coolify doesn't run.
- A stop (`POST /api/v1/applications/{uuid}/stop`, answered `200`) removes the application's
  containers some time after the answer. With `docker_cleanup` false it prunes no image, which it
  would otherwise do.
- What a takeover's move reads of how an application or a database is set, and of an application's
  latest deployments (`coolify_setups` checks each). A deploy of the landlord's image reads the
  same, for the application's health check and for a deployment that's under way. A put-back sets
  the application's pin to what it was, with the deploy's own `PATCH` and no start after it.
- Coolify's own version is text, not JSON (`GET /api/v1/version`, answered `200`), such as `4.7.13`:
  `coolify_version` judges it.
- These are Coolify's documented API. The restart, the engine, and the branch have run against a
  real Coolify, and so have the takeover's reads and the put-back's pin
  (`docs/operations/proofs.md`). The logs, the host, the source, the settings a
  migration takes, and all that a move to the landlord's build asks are not yet run in a proof
  there: they're from Coolify 4.7.13's source, `app/Http/Controllers/Api/ApplicationsController.php`
  and `app/Jobs/ApplicationDeploymentJob.php`.

Anything else raises `VendorFailed`, whose reason never holds Coolify's text, its token, or the
value set.
"""

import base64
import json
import re
import threading
from collections.abc import Mapping, Sequence
from typing import Final
from urllib.parse import quote

from sds.checks.json_object import list_from, object_from
from sds.identity_and_secrets.address_characters import HTTPS_SCHEME
from sds.identity_and_secrets.landlord_create_app import is_a_branch
from sds.identity_and_secrets.landlord_set import is_a_variable_name
from sds.identity_and_secrets.outbound import NoAnswer, Outbound, Refused, Reply
from sds.identity_and_secrets.placed_file import PlacedCredential, read_placed
from sds.landlord.app_copies import AppCopy, Variable
from sds.landlord.app_database import host_in
from sds.landlord.clients import APP_ID, REPOSITORY_NAME
from sds.landlord.coolify_copies import as_sent, conflicts_in, copied_variables_in, copy_in
from sds.landlord.coolify_replies import (
    domains_in,
    name_in,
    places_in,
    storage_in,
    variables_in,
)
from sds.landlord.coolify_setups import app_setup_in, database_setup_in, deployments_in
from sds.landlord.setups import AppSetup, DatabaseSetup, Deployments
from sds.landlord.vendors import (
    AppBranch,
    AppPlace,
    AppSettings,
    AppSource,
    AppStorage,
    AppVariables,
    HostEntry,
    NewResource,
    NothingMade,
    VendorFailed,
)

TIMEOUT: Final = 30.0
HEADERS: Final = {"Content-Type": "application/json", "User-Agent": "sds-landlord/1"}
APPLICATIONS: Final = "/api/v1/applications"
DEPLOY: Final = "/api/v1/deploy"
DATABASES: Final = "/api/v1/databases"
PROJECTS: Final = "/api/v1/projects"
DEPLOYMENTS: Final = "/api/v1/deployments/applications"
# How many of an application's latest deployments are read: each can hold a long log.
LATEST: Final = 5
VERSION: Final = "/api/v1/version"
# A version, whole: dotted numbers, and a pre-release's own part.
A_VERSION: Final = re.compile(rb"[0-9]{1,4}(?:\.[0-9]{1,4}){2}(?:-[a-z0-9.]{1,20})?")
# What Coolify answers when it refuses an ask outright: malformed, unauthorized, forbidden, not
# found, or not valid. It made nothing.
NOTHING_MADE: Final = frozenset({400, 401, 403, 404, 422})
# What Coolify answers when another resource holds a domain.
HELD: Final = 409
# What Coolify answers for an application that it doesn't have, as one that was deleted.
GONE: Final = 404
GONE_MESSAGE: Final = "Application not found."
# What stands between an image's name and its digest's hex.
DIGEST: Final = "@sha256:"
# The tag an app's image has before its first deploy. Coolify takes a create with none as `latest`.
NOT_BUILT: Final = "not-built-yet"
# What the proxy lets one address send a Change Manager: on average each minute, and at once.
REQUESTS_A_MINUTE: Final = 120
REQUESTS_AT_ONCE: Final = 60
# The proxy's certificate resolver, by the name Coolify gives it on a server unless it's changed.
CERTIFICATES: Final = "letsencrypt"


class Coolify:
    def __init__(self, host: str, token: PlacedCredential, outbound: Outbound) -> None:
        self._host = host
        self._token = token
        self._outbound = outbound
        self._locks: dict[str, threading.Lock] = {}
        self._locks_lock = threading.Lock()

    def __repr__(self) -> str:
        return f"Coolify({self._host})"

    def deploy(self, app: str, commit: str) -> None:
        with self._lock_for(app):
            self._pin_and_start(app, commit)

    def version(self) -> str:
        given = self._send("GET", VERSION, None, 200).strip()
        if A_VERSION.fullmatch(given) is None:
            raise VendorFailed("Coolify's reply isn't one version")
        return given.decode("ascii")

    def _lock_for(self, app: str) -> threading.Lock:
        """One lock for each application, so one deploy's pin and start never interleave with
        another's for the same application, which would start the other's commit."""
        with self._locks_lock:
            return self._locks.setdefault(app, threading.Lock())

    def pin(self, app: str, commit: str) -> None:
        with self._lock_for(app):
            self._pin(app, commit)

    def _pin(self, app: str, commit: str) -> None:
        pinned = self._send("PATCH", f"{APPLICATIONS}/{app}", {"git_commit_sha": commit}, 200)
        if object_from(pinned) != {"uuid": app}:
            raise VendorFailed("Coolify didn't pin the application to the commit")

    def _pin_and_start(self, app: str, commit: str) -> None:
        self._pin(app, commit)
        self.start(app)

    def name_image(self, app: str, commit: str) -> None:
        # The commit is pinned too: Coolify tells the app's container the one it deploys, which is
        # how an app says what it runs, and a restart of its takes that one as the image's tag.
        tagged = {"docker_registry_image_tag": commit, "git_commit_sha": commit}
        named = self._send("PATCH", f"{APPLICATIONS}/{app}", tagged, 200)
        if object_from(named) != {"uuid": app}:
            raise VendorFailed("Coolify didn't name the image in the application")

    def app_image(self, app: str) -> str:
        given = self._application(app)
        if given.get("build_pack") != "dockerimage":
            raise VendorFailed("the application doesn't run an image the landlord names")
        name, tag = (given.get(f"docker_registry_image_{each}") for each in ("name", "tag"))
        if not isinstance(name, str) or not isinstance(tag, str):
            raise VendorFailed("Coolify's reply doesn't give the application's image")
        return f"{name}:{tag}"

    def start(self, app: str) -> None:
        started = object_from(self._send("POST", DEPLOY, None, 200, query=(("uuid", app),))) or {}
        deployments = started.get("deployments")
        if not isinstance(deployments, list) or not any(
            _is_a_deployment_of(each, app) for each in deployments
        ):
            raise VendorFailed("Coolify didn't start a deployment of the application")

    def set_variable(self, app: str, name: str, value: str) -> None:
        body = {"data": [{"key": name, "value": value}]}
        variables = list_from(self._send("PATCH", f"{APPLICATIONS}/{app}/envs/bulk", body, 201))
        if variables is None or not any(
            isinstance(each, dict) and each.get("key") == name for each in variables
        ):
            raise VendorFailed("Coolify didn't set the variable")

    def create_app(
        self,
        new: NewResource,
        image: str,
        port: int,
        domains: Sequence[str],
        hosts: Sequence[HostEntry],
    ) -> str:
        options = {
            "instant_deploy": False,
            "is_auto_deploy_enabled": False,
            # Coolify stops the container before only once the new one passes this check. It never
            # waits for the image's own HEALTHCHECK, so with this off it waits for nothing.
            "health_check_enabled": True,
        }
        served = _served(domains) | run_options(hosts) | options
        return self._create_to_run(new, (image, NOT_BUILT), port, served)

    def create_database(self, new: NewResource, image: str) -> str:
        database = {"image": image, "is_public": False, "instant_deploy": True}
        return self._create(f"{DATABASES}/postgresql", _placed(new) | database, 201)

    def create_image_app(
        self,
        new: NewResource,
        image: str,
        port: int,
        domains: Sequence[str],
        hosts: Sequence[HostEntry],
    ) -> str:
        served = _served(domains) | _limited(domains, port) | run_options(hosts)
        return self._create_from_image(new, image, port, served | {"instant_deploy": True})

    def _create_from_image(
        self, new: NewResource, image: str, port: int, options: Mapping[str, object]
    ) -> str:
        """Creates an application from `image`, pinned by its digest."""
        name, digest = image.split(DIGEST)
        return self._create_to_run(new, (name, digest), port, options)

    def _create_to_run(
        self, new: NewResource, image: tuple[str, str], port: int, options: Mapping[str, object]
    ) -> str:
        """Creates an application that runs `image`, a name and what Coolify keeps as its tag."""
        name, tag = image
        pulled = {
            "docker_registry_image_name": name,
            "docker_registry_image_tag": tag,
            "ports_exposes": str(port),
        }
        path = f"{APPLICATIONS}/dockerimage"
        return self._create(path, _placed(new) | pulled | dict(options), 201)

    def restart(self, app: str) -> None:
        given = object_from(self._send("POST", f"{APPLICATIONS}/{app}/restart", None, 200)) or {}
        deployment = given.get("deployment_uuid")
        if not isinstance(deployment, str) or not deployment.strip():
            raise VendorFailed("Coolify didn't queue the application's restart")

    def app_logs(self, app: str, lines: int) -> str:
        return self._logs(f"{APPLICATIONS}/{app}/logs", lines)

    def database_logs(self, database: str, lines: int) -> str:
        return self._logs(f"{DATABASES}/{database}/logs", lines)

    def database_engine(self, database: str) -> str:
        given = object_from(self._send("GET", f"{DATABASES}/{database}", None, 200)) or {}
        engine = given.get("database_type")
        if not isinstance(engine, str) or not engine.strip():
            raise VendorFailed("Coolify's reply doesn't give the database's engine")
        return engine

    def database_host(self, database: str) -> str:
        given = object_from(self._send("GET", f"{DATABASES}/{database}", None, 200)) or {}
        address = given.get("internal_db_url")
        host = host_in(address) if isinstance(address, str) else None
        if host is None:
            raise VendorFailed("Coolify's reply doesn't give the database's address")
        return host

    def app_source(self, app: str) -> AppSource:
        given = self._application(app)
        if given.get("build_pack") != "dockerfile":
            raise VendorFailed("the application isn't built from a Dockerfile")
        folder = _relative(given.get("base_directory"))
        dockerfile = _relative(given.get("dockerfile_location"))
        if folder is None or not dockerfile:
            raise VendorFailed("Coolify's reply doesn't give the application's Dockerfile")
        return AppSource(_deployed_from(given), folder, dockerfile)

    def app_branch(self, app: str) -> AppBranch:
        return _deployed_from(self._application(app))

    def deploys_on_a_push(self, app: str) -> bool:
        settings = self._application(app).get("settings")
        given = settings.get("is_auto_deploy_enabled") if isinstance(settings, dict) else None
        if type(given) is not bool:
            raise VendorFailed("Coolify's reply doesn't say whether a push deploys the application")
        return given

    def _application(self, app: str) -> dict:
        return object_from(self._send("GET", f"{APPLICATIONS}/{app}", None, 200)) or {}

    def app_settings(self, app: str) -> AppSettings:
        listed = list_from(self._send("GET", f"{APPLICATIONS}/{app}/envs", None, 200))
        variables = [each for each in listed or [] if isinstance(each, dict)]
        if listed is None or len(variables) != len(listed):
            raise VendorFailed("Coolify's reply doesn't list the application's variables")
        settings: dict[str, str] = {}
        for each in variables:
            if each.get("is_preview") is True or each.get("is_runtime") is False:
                continue
            key, resolved = each.get("key"), each.get("real_value")
            value = resolved if isinstance(resolved, str) else each.get("value")
            if not isinstance(key, str) or not is_a_variable_name(key) or key in settings:
                raise VendorFailed("Coolify's list holds a variable that isn't named once")
            if not isinstance(value, str):
                raise VendorFailed("Coolify's list holds a variable with no value")
            settings[key] = value
        return AppSettings(settings)

    def has_app(self, app: str) -> bool:
        reply = self._ask("GET", f"{APPLICATIONS}/{app}", None)
        given = object_from(reply.body) or {}
        if reply.status == 200 and given.get("uuid") == app:
            return True
        if reply.status == GONE and given.get("message") == GONE_MESSAGE:
            return False
        raise VendorFailed(
            f"Coolify answered {reply.status}, and doesn't say whether it has the application"
        )

    def app_name(self, app: str) -> str:
        return name_in(self._application(app))

    def app_domains(self, app: str) -> tuple[str, ...]:
        return domains_in(self._application(app))

    def app_storage(self, app: str) -> tuple[AppStorage, ...]:
        given = object_from(self._send("GET", f"{APPLICATIONS}/{app}/storages", None, 200))
        return storage_in(given or {})

    def app_places(self, app: str) -> tuple[AppPlace, ...]:
        path = f"{APPLICATIONS}/{app}/destinations"
        return places_in(list_from(self._send("GET", path, None, 200)))

    def app_variables(self, app: str) -> AppVariables:
        return variables_in(list_from(self._send("GET", f"{APPLICATIONS}/{app}/envs", None, 200)))

    def app_setup(self, app: str) -> AppSetup:
        return app_setup_in(self._application(app))

    def app_copy(self, app: str) -> AppCopy:
        tasks = self._send("GET", f"{APPLICATIONS}/{app}/scheduled-tasks", None, 200)
        return copy_in(self._application(app), list_from(tasks))

    def copied_variables(self, app: str) -> tuple[Variable, ...]:
        given = self._send("GET", f"{APPLICATIONS}/{app}/envs", None, 200)
        return copied_variables_in(list_from(given))

    def give_settings(self, app: str, settings: Mapping[str, object]) -> None:
        self._change(app, dict(settings))

    def give_variables(self, app: str, variables: Sequence[Variable]) -> None:
        if not variables:
            return
        body = {"data": [as_sent(each) for each in variables]}
        given = list_from(self._send("PATCH", f"{APPLICATIONS}/{app}/envs/bulk", body, 201))
        if given is None or len(given) != len(variables):
            raise VendorFailed("Coolify didn't set the variables")

    def serve_at(self, app: str, domains: Sequence[str], instead_of: str) -> None:
        wanted: dict[str, object] = {"domains": ",".join(domains)}
        path = f"{APPLICATIONS}/{app}"
        reply = self._ask("PATCH", path, wanted)
        if reply.status == HELD:
            holders = conflicts_in(object_from(reply.body) or {})
            if holders != {instead_of}:
                raise VendorFailed("another resource holds a domain of the application's")
            reply = self._ask("PATCH", path, wanted | {"force_domain_override": True})
        if reply.status != 200 or object_from(reply.body) != {"uuid": app}:
            raise VendorFailed(f"Coolify answered {reply.status} to the application's domains")
        if self.app_domains(app) != tuple(sorted(domains)):
            raise VendorFailed("Coolify didn't keep the application's domains")

    def stop(self, app: str) -> None:
        query = (("docker_cleanup", "false"),)
        self._send("POST", f"{APPLICATIONS}/{app}/stop", None, 200, query=query)

    def _change(self, app: str, changes: dict[str, object]) -> None:
        changed = self._send("PATCH", f"{APPLICATIONS}/{app}", changes, 200)
        if object_from(changed) != {"uuid": app}:
            raise VendorFailed("Coolify didn't change the application")

    def database_setup(self, database: str) -> DatabaseSetup:
        path = f"{DATABASES}/{database}"
        return database_setup_in(object_from(self._send("GET", path, None, 200)) or {})

    def deployments(self, app: str) -> Deployments:
        query = (("take", str(LATEST)),)
        given = self._send("GET", f"{DEPLOYMENTS}/{app}", None, 200, query=query)
        return deployments_in(object_from(given) or {})

    def app_named(self, project: str, environment: str, name: str) -> str | None:
        return self._named(project, environment, "applications", name)

    def database_named(self, project: str, environment: str, name: str) -> str | None:
        return self._named(project, environment, "postgresqls", name)

    def _named(self, project: str, environment: str, key: str, name: str) -> str | None:
        path = f"{PROJECTS}/{quote(project, safe='')}/{quote(environment, safe='')}"
        listed = (object_from(self._send("GET", path, None, 200)) or {}).get(key)
        if not isinstance(listed, list) or not all(isinstance(each, dict) for each in listed):
            raise VendorFailed("Coolify's environment doesn't list its resources")
        resources: list[dict] = listed
        found = [each.get("uuid") for each in resources if each.get("name") == name]
        if len(found) > 1:
            raise VendorFailed("Coolify holds more than one resource of the name")
        if not found:
            return None
        uuid = found[0]
        if not isinstance(uuid, str) or APP_ID.fullmatch(uuid) is None:
            raise VendorFailed("Coolify's list doesn't give the resource's uuid")
        return uuid

    def _logs(self, path: str, lines: int) -> str:
        given = object_from(self._send("GET", path, None, 200, query=(("lines", str(lines)),)))
        logs = (given or {}).get("logs")
        if not isinstance(logs, str):
            raise VendorFailed("Coolify's reply doesn't give the logs as text")
        return logs

    def _create(self, path: str, body: dict[str, object], expected: int) -> str:
        given = object_from(self._send("POST", path, body, expected)) or {}
        uuid = given.get("uuid")
        if not isinstance(uuid, str) or APP_ID.fullmatch(uuid) is None:
            raise VendorFailed("Coolify's reply doesn't give the new resource's uuid")
        return uuid

    def _send(
        self,
        method: str,
        path: str,
        body: object,
        expected: int,
        *,
        query: Sequence[tuple[str, str]] = (),
    ) -> bytes:
        """The reply's body, when Coolify answers `expected`; otherwise `VendorFailed`."""
        reply = self._ask(method, path, body, query=query)
        if reply.status != expected:
            failed = NothingMade if reply.status in NOTHING_MADE else VendorFailed
            raise failed(f"Coolify answered {reply.status}, not {expected}")
        return reply.body

    def _ask(
        self,
        method: str,
        path: str,
        body: object,
        *,
        query: Sequence[tuple[str, str]] = (),
    ) -> Reply:
        """Coolify's reply, whatever its status; `VendorFailed` when there's none."""
        token = read_placed(self._token, "Coolify's token")
        if isinstance(token, str):
            raise NothingMade(token)
        try:
            return self._outbound.send(
                method,
                self._host,
                path,
                query=query,
                headers=HEADERS,
                permit=lambda m, h, p: (m, h, p) == (method, self._host, path),
                credential=token,
                body=None if body is None else json.dumps(body).encode(),
                timeout=TIMEOUT,
            )
        except (Refused, NoAnswer, ValueError) as error:
            # A request the guard refused was never sent, so it made nothing.
            unsent = NothingMade if isinstance(error, Refused) else VendorFailed
            raise unsent(f"Coolify gave no answer: {type(error).__name__}") from None


def _placed(new: NewResource) -> dict[str, object]:
    """Where a new resource goes, and its name and limits, in Coolify's keys: its CPUs as a number
    of cores and its memory in MiB."""
    return {
        "name": new.name,
        "project_uuid": new.project,
        "environment_name": new.environment,
        "server_uuid": new.server,
        "destination_uuid": new.destination,
        "limits_cpus": f"{new.cpu_millicores / 1000:g}",
        "limits_memory": f"{new.memory_mib}m",
    }


def _served(domains: Sequence[str]) -> dict[str, object]:
    """The application's domains, each served over HTTPS by Coolify's proxy, plain HTTP
    redirected there, and no other; none when it's given none."""
    served = ",".join(f"{HTTPS_SCHEME}{each}" for each in domains)
    named: dict[str, object] = {"domains": served} if domains else {}
    return named | {
        "is_force_https_enabled": True,
        "autogenerate_domain": False,
        "force_domain_override": False,
    }


def _limited(domains: Sequence[str], port: int) -> dict[str, object]:
    """The application's whole set of proxy labels, in place of the ones Coolify would make."""
    labels = ["traefik.enable=true"]
    for domain in domains:
        labels += _labels_for(domain, port)
    return {
        "custom_labels": base64.b64encode("\n".join(labels).encode("ascii")).decode("ascii"),
        "is_container_label_readonly_enabled": False,
    }


def _labels_for(domain: str, port: int) -> list[str]:
    """Traefik's labels that serve `domain` from `port` over HTTPS with its certificate, limiting
    the requests from each address, and redirect plain HTTP there. A dot would split a name in a
    label, and no host holds an underscore, so the names are each domain's own."""
    name = domain.replace(".", "_")
    http = "traefik.http"
    secure, plain = f"{http}.routers.{name}-https", f"{http}.routers.{name}-http"
    limit = f"{http}.middlewares.{name}-limit.ratelimit"
    rule = f"rule=Host(`{domain}`)"
    return [
        f"{limit}.average={REQUESTS_A_MINUTE}",
        f"{limit}.period=1m",
        f"{limit}.burst={REQUESTS_AT_ONCE}",
        f"{http}.middlewares.{name}-to-https.redirectscheme.scheme=https",
        f"{http}.services.{name}.loadbalancer.server.port={port}",
        f"{secure}.{rule}",
        f"{secure}.entryPoints=https",
        f"{secure}.tls=true",
        f"{secure}.tls.certresolver={CERTIFICATES}",
        f"{secure}.middlewares={name}-limit",
        f"{secure}.service={name}",
        f"{plain}.{rule}",
        f"{plain}.entryPoints=http",
        f"{plain}.middlewares={name}-to-https",
        f"{plain}.service={name}",
    ]


def run_options(hosts: Sequence[HostEntry]) -> dict[str, object]:
    """The application's host entries, as Coolify's custom options for its container."""
    entries = " ".join(f"--add-host {each.name}:{each.address}" for each in hosts)
    return {"custom_docker_run_options": entries}


def _deployed_from(given: dict) -> AppBranch:
    """The repository and the branch an application's reply gives, each checked."""
    repository, branch = given.get("git_repository"), given.get("git_branch")
    if not isinstance(repository, str) or REPOSITORY_NAME.fullmatch(repository) is None:
        raise VendorFailed("Coolify's reply doesn't give the application's repository")
    if not isinstance(branch, str) or not is_a_branch(branch):
        raise VendorFailed("Coolify's reply doesn't give the application's branch")
    return AppBranch(repository, branch)


def _relative(path: object) -> str | None:
    """A path Coolify gives from the repository's root, relative, with no leading or trailing
    slash: `` for the root. None for one that isn't a plain path in the repository."""
    if not isinstance(path, str) or not path.startswith("/"):
        return None
    parts = [part for part in path.split("/") if part]
    if any(part in (".", "..") for part in parts):
        return None
    return "/".join(parts)


def _is_a_deployment_of(deployment: object, app: str) -> bool:
    return (
        isinstance(deployment, dict)
        and deployment.get("resource_uuid") == app
        and isinstance(deployment.get("deployment_uuid"), str)
        and bool(deployment["deployment_uuid"].strip())
    )
