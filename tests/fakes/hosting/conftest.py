"""A fake Coolify and a fake member's app, each standing where the HTTPS sender stands. A deploy
Coolify starts puts the commit it was pinned to live in the app at once, and an application's read
gives the repository and the branch it deploys from. Nothing here is real."""

import json
import secrets
import threading
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlsplit

from sds.identity_and_secrets.outbound import Reply
from sds.instance.build_commit import COMMIT_FIELD

APPLICATIONS = "/api/v1/applications/"
DEPLOY = "/api/v1/deploy"
VERSION_PATH = "/version"
COOLIFYS_VERSION_PATH = "/api/v1/version"
HEALTH_PATH = "/health"


def json_reply(status, body):
    return Reply(status, json.dumps(body).encode())


@dataclass
class App:
    """A member's app: it reports the commit it runs at `VERSION_PATH`, and answers its health
    check at `HEALTH_PATH`, which passes on any commit, or on `healthy_on` alone when it's set. Each
    read is kept, as the path and the commit the app ran then."""

    commit: str
    healthy_on: str | None = None
    read: list[tuple[str, str]] = field(default_factory=list)

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        path = urlsplit(url).path
        if method == "GET" and path in (VERSION_PATH, HEALTH_PATH):
            self.read.append((path, self.commit))
        if (method, path) == ("GET", VERSION_PATH):
            return json_reply(200, {COMMIT_FIELD: self.commit})
        if (method, path) == ("GET", HEALTH_PATH):
            return json_reply(200 if self.healthy_on in (None, self.commit) else 503, {})
        return None


@dataclass
class Coolify:
    """Coolify's API for its applications, each an `App` by its uuid, deployed from the
    repository (`owner/name`) and the branch `sources` gives by uuid: a GET reads those, or
    Coolify's version, a PATCH pins the commit, and a deploy starts it. Each deploy started is
    kept, as the uuid and the commit."""

    apps: dict[str, App]
    sources: dict[str, tuple[str, str]]
    pinned: dict[str, str] = field(default_factory=dict)
    deployed: list[tuple[str, str]] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        parts = urlsplit(url)
        with self._lock:
            if (method, parts.path) == ("GET", COOLIFYS_VERSION_PATH):
                return Reply(200, b"4.7.13")
            uuid = parts.path.removeprefix(APPLICATIONS)
            if (method, parts.path) == ("GET", APPLICATIONS + uuid) and uuid in self.sources:
                repository, branch = self.sources[uuid]
                read = {"uuid": uuid, "git_repository": repository, "git_branch": branch}
                return json_reply(200, read)
            if method == "PATCH" and parts.path.startswith(APPLICATIONS):
                self.pinned[uuid] = json.loads(body)["git_commit_sha"]
                return json_reply(200, {"uuid": uuid})
            if (method, parts.path) == ("GET", DEPLOY):
                # Coolify 4.7.11 starts a deploy only on POST; a GET is answered 405.
                return json_reply(405, {"message": "This endpoint has changed to a POST request."})
            if (method, parts.path) == ("POST", DEPLOY):
                uuid = dict(parse_qsl(parts.query))["uuid"]
                self.deployed.append((uuid, self.pinned[uuid]))
                self.apps[uuid].commit = self.pinned[uuid]
                started = {"resource_uuid": uuid, "deployment_uuid": secrets.token_hex(8)}
                return json_reply(200, {"deployments": [started]})
            return None
