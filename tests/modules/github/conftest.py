"""A fake GitHub, made-up repositories and commits, and a made-up token. Nothing here is real.

The fake stands where the HTTPS sender stands, under the outbound guard, so every request a test
makes goes through the real guard and the real permit.
"""

import base64
import json
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlsplit

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.values import SecretValue
from sds.modules.github.reader import ENTRIES_KEY, LOCK_FILE, MANIFEST, GitHubReader
from sds.modules.github.repository import Repository

MADE_UP_TOKEN = "made-up-github-token-for-tests"
COMMIT = "a" * 40
OTHER_COMMIT = "b" * 40
THIRD_COMMIT = "c" * 40
TIMEOUT = 5.0


@dataclass(frozen=True)
class Sent:
    method: str
    url: str
    headers: dict[str, str]
    body: bytes | None
    timeout: float

    @property
    def path(self) -> str:
        return urlsplit(self.url).path

    @property
    def query(self) -> dict[str, str]:
        return dict(parse_qsl(urlsplit(self.url).query))


@dataclass
class FakeGitHub:
    """Answers a request by its path and query. A request nothing answers gets GitHub's 404.

    Each route holds a list of replies, given out in turn; the last one is given out from then on.
    """

    routes: dict[tuple[str, frozenset[tuple[str, str]]], list[Reply]] = field(default_factory=dict)
    sent: list[Sent] = field(default_factory=list)
    raises: Exception | None = None

    def on(self, path: str, *replies: object, **query: object) -> None:
        key = (path, frozenset((name, str(value)) for name, value in query.items()))
        self.routes[key] = [_reply(reply) for reply in replies]

    def __call__(self, method, url, headers, body, timeout, largest_body=None) -> Reply:
        self.sent.append(Sent(method, url, dict(headers), body, timeout))
        if self.raises is not None:
            raise self.raises
        parts = urlsplit(url)
        key = (parts.path, frozenset(parse_qsl(parts.query)))
        replies = self.routes.get(key)
        if not replies:
            return Reply(404, b'{"message": "Not Found"}')
        return replies.pop(0) if len(replies) > 1 else replies[0]


def _reply(reply: object) -> Reply:
    if isinstance(reply, Reply):
        return reply
    return Reply(200, json.dumps(reply).encode())


@pytest.fixture
def token():
    return SecretValue(MADE_UP_TOKEN)


@pytest.fixture
def github():
    return FakeGitHub()


@pytest.fixture
def waits():
    return []


@pytest.fixture
def outbound(github, waits):
    return Outbound(github, sleep=waits.append)


@pytest.fixture
def repository():
    return Repository("example-owner", "example-app")


@pytest.fixture
def reader(repository, token, outbound):
    return GitHubReader(repository, token, outbound, timeout=TIMEOUT)


class Made:
    """Made-up values and GitHub bodies, for tests to build replies from."""

    REPO = "/repos/example-owner/example-app"
    TOKEN = MADE_UP_TOKEN
    COMMIT = COMMIT
    OTHER_COMMIT = OTHER_COMMIT
    THIRD_COMMIT = THIRD_COMMIT
    TIMEOUT = TIMEOUT

    APP_ID = 15368

    @classmethod
    def run(
        cls, name="tests", status="completed", conclusion="success", head=COMMIT, number=1, app=None
    ):
        """One check run or one workflow run: GitHub gives both these fields, and the app that
        ran it, by default the app the made-up protection names."""
        return {
            "id": number,
            "name": name,
            "head_sha": head,
            "status": status,
            "conclusion": conclusion,
            "app": {"id": cls.APP_ID if app is None else app, "slug": "made-up-app"},
        }

    @staticmethod
    def check_runs(*runs, total=None):
        return {"total_count": len(runs) if total is None else total, "check_runs": list(runs)}

    @staticmethod
    def workflow_runs(*runs, total=None):
        return {"total_count": len(runs) if total is None else total, "workflow_runs": list(runs)}

    @staticmethod
    def pull_request(number=7, state="open", merged=False, head=COMMIT, merge_commit=OTHER_COMMIT):
        return {
            "number": number,
            "state": state,
            "merged": merged,
            "head": {"sha": head},
            "merge_commit_sha": merge_commit,
        }

    @classmethod
    def protection(cls, *contexts, app_id=APP_ID):
        return {
            "strict": True,
            "contexts": list(contexts),
            "checks": [{"context": context, "app_id": app_id} for context in contexts],
        }

    @staticmethod
    def repository(default_branch):
        """GitHub's reply for the repository itself, naming its default branch."""
        return {"full_name": "example-owner/example-app", "default_branch": default_branch}

    @staticmethod
    def ref(commit, branch="main"):
        """GitHub's reply for a branch's ref, naming its commit."""
        return {
            "ref": f"refs/heads/{branch}",
            "node_id": "made-up-node",
            "object": {"type": "commit", "sha": commit, "url": "https://api.github.com/made-up"},
        }

    @staticmethod
    def comparison(status, merge_base, files=None, commits=None):
        """A comparison, with the list of files it changed and of its commits when given."""
        body: dict[str, object] = {"status": status, "merge_base_commit": {"sha": merge_base}}
        if files is not None:
            body["files"] = list(files)
        if commits is not None:
            body["commits"] = commits
        return body

    @staticmethod
    def file(filename, status="modified", **more):
        return {"filename": filename, "status": status, **more}

    @classmethod
    def on_check_runs(cls, github, commit, *pages, name="tests"):
        for number, page in enumerate(pages, start=1):
            github.on(
                f"{cls.REPO}/commits/{commit}/check-runs",
                page,
                check_name=name,
                filter="latest",
                per_page=100,
                page=number,
            )

    @classmethod
    def on_workflow_runs(cls, github, commit, *pages):
        for number, page in enumerate(pages, start=1):
            github.on(f"{cls.REPO}/actions/runs", page, head_sha=commit, per_page=100, page=number)

    @classmethod
    def on_commit(cls, github, commit):
        github.on(f"{cls.REPO}/commits/{commit}", {"sha": commit})

    @staticmethod
    def commit_with_tree(commit, tree):
        """GitHub's reply for a commit, with the sha of its tree."""
        return {"sha": commit, "commit": {"tree": {"sha": tree}}}

    @staticmethod
    def entry(path, mode="100644", kind="blob"):
        """One entry of a tree: GitHub's `type` is `kind` here."""
        return {"path": path, "mode": mode, "type": kind, "sha": "f" * 40}

    @staticmethod
    def tree(sha, *entries, truncated=False):
        return {"sha": sha, "tree": list(entries), "truncated": truncated}

    @classmethod
    def on_modes(cls, github, commit, tree_sha, *entries):
        """Answers the modes read at `commit`, whose tree is `tree_sha`, with `entries`."""
        github.on(f"{cls.REPO}/commits/{commit}", cls.commit_with_tree(commit, tree_sha))
        github.on(f"{cls.REPO}/git/trees/{tree_sha}", cls.tree(tree_sha, *entries), recursive=1)

    @staticmethod
    def lock(entries, version=3):
        """npm's lock file, with `entries` under its key for what it locks."""
        root = {"": {"name": "example-app", "version": "1.0.0"}}
        return {"name": "example-app", "lockfileVersion": version, ENTRIES_KEY: root | entries}

    @staticmethod
    def contents(lock, **changed):
        """GitHub's reply for a file: its bytes in base64, wrapped in lines as GitHub sends it."""
        raw = lock if isinstance(lock, bytes) else json.dumps(lock).encode()
        body = {
            "type": "file",
            "encoding": "base64",
            "size": len(raw),
            "name": LOCK_FILE,
            "path": LOCK_FILE,
            "sha": "d" * 40,
            "content": base64.encodebytes(raw).decode(),
        }
        return body | changed

    @classmethod
    def on_lock(cls, github, commit, *replies):
        github.on(f"{cls.REPO}/contents/{LOCK_FILE}", *replies, ref=commit)

    @classmethod
    def manifest_contents(cls, text, **changed):
        """GitHub's reply for npm's manifest holding `text`, which is bytes or text."""
        raw = text if isinstance(text, bytes) else text.encode()
        return cls.contents(raw, name=MANIFEST, path=MANIFEST) | changed

    @classmethod
    def on_manifest(cls, github, commit, *replies):
        github.on(f"{cls.REPO}/contents/{MANIFEST}", *replies, ref=commit)


@pytest.fixture
def made():
    return Made
