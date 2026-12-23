"""What the kit asks of Coolify 4.7.13 beside the landlord's own asks: a project, the networks'
uuids as Coolify knows them, the landlord's service, and the instance's application. It's the
landlord's adapter with these added, so each reply is checked the same way (rule 30) and the token
is never in a reason. Coolify answers 405 to a GET of a deploy, a start, or a stop, so each is a
POST.

What each answers is from Coolify 4.7.13's source; none has been run against a Coolify yet.
"""

import base64
from collections.abc import Mapping, Sequence
from typing import Final

from sds.checks.json_object import list_from
from sds.landlord.clients import APP_ID
from sds.landlord.coolify import (
    APPLICATIONS,
    DATABASES,
    DEPLOY,
    PROJECTS,
    Coolify,
    run_options,
)
from sds.landlord.vendors import HostEntry, NewResource, VendorFailed

SERVICES: Final = "/api/v1/services"
SERVERS: Final = "/api/v1/servers"
# The proxy's labels for an application with no public address: none is served.
NOT_SERVED: Final = "traefik.enable=false"


class KitsCoolify(Coolify):
    def project(self, name: str) -> tuple[str, bool]:
        """The uuid of the project `name`, and whether it was made now."""
        listed = self._list(PROJECTS)
        found = [each.get("uuid") for each in listed if each.get("name") == name]
        if len(found) > 1:
            raise VendorFailed("Coolify holds more than one project of the name")
        if found:
            return _uuid(found[0]), False
        return self._create(PROJECTS, {"name": name}, 201), True

    def destinations(self, server: str) -> dict[str, str]:
        """The uuid of each of the server's destinations, by its network's name."""
        listed = self._list(f"{SERVERS}/{server}/destinations")
        return {str(each.get("network")): _uuid(each.get("uuid")) for each in listed}

    def service_named(self, project: str, environment: str, name: str) -> str | None:
        return self._named(project, environment, "services", name)

    def create_service(
        self, name: str, project: str, environment: str, server: str, destination: str, compose: str
    ) -> str:
        """Makes a service from the compose file `compose`, not started; its uuid."""
        body = {
            "name": name,
            "project_uuid": project,
            "environment_name": environment,
            "server_uuid": server,
            "destination_uuid": destination,
            "docker_compose_raw": base64.b64encode(compose.encode()).decode("ascii"),
            "instant_deploy": False,
        }
        return self._create(SERVICES, body, 201)

    def set_service_variables(self, service: str, variables: Mapping[str, str]) -> None:
        data = [
            {"key": name, "value": value, "is_literal": True} for name, value in variables.items()
        ]
        body = {"data": data}
        listed = list_from(self._send("PATCH", f"{SERVICES}/{service}/envs/bulk", body, 201)) or []
        held = {each.get("key") for each in listed if isinstance(each, dict)}
        if not set(variables) <= held:
            raise VendorFailed("Coolify didn't set every variable of the service")

    def start_service(self, service: str) -> None:
        self._send("POST", f"{SERVICES}/{service}/start", None, 200)

    def stop_service(self, service: str) -> None:
        """Stops the service and keeps its image, which Coolify would remove by default."""
        kept = (("docker_cleanup", "false"),)
        self._send("POST", f"{SERVICES}/{service}/stop", None, 200, query=kept)

    def start_database(self, database: str) -> None:
        self._send("POST", f"{DATABASES}/{database}/start", None, 200)

    def create_private_app(
        self,
        new: NewResource,
        image: str,
        port: int,
        container: str,
        hosts: Sequence[HostEntry],
    ) -> str:
        """Makes an application from `image` with no public address, whose container is always
        named `container`, with `hosts` as its host entries, not deployed; its uuid."""
        options = {
            "autogenerate_domain": False,
            "custom_labels": base64.b64encode(NOT_SERVED.encode()).decode("ascii"),
            "is_container_label_readonly_enabled": False,
            "custom_internal_name": container,
            "health_check_enabled": False,
            "instant_deploy": False,
        }
        return self._create_from_image(new, image, port, options | run_options(hosts))

    def set_hosts(self, app: str, hosts: Sequence[HostEntry]) -> None:
        """Sets the application's host entries, which its next deploy gives its container."""
        self._send("PATCH", f"{APPLICATIONS}/{app}", run_options(hosts), 200)

    def start_app(self, app: str) -> None:
        """Starts a deploy of the application as Coolify holds it."""
        self._send("POST", DEPLOY, None, 200, query=(("uuid", app),))

    def _list(self, path: str) -> list[dict]:
        listed = list_from(self._send("GET", path, None, 200))
        objects = [each for each in listed or [] if isinstance(each, dict)]
        if listed is None or len(objects) != len(listed):
            raise VendorFailed("Coolify's reply isn't a list of objects")
        return objects


def _uuid(given: object) -> str:
    if not isinstance(given, str) or APP_ID.fullmatch(given) is None:
        raise VendorFailed("Coolify's list gives no uuid")
    return given
