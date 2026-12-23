"""A fake GitHub that keeps state: each repository's git objects, branches, and pull requests, and
the App's installation tokens. It stands where the HTTPS sender stands, for the landlord's GitHub
adapters and for the instance's GitHub and toolchain modules alike, so a commit one writes is the
commit the other reads. Nothing here is real.

It answers the requests SDS sends, in the shapes GitHub's REST and GraphQL references give, and
asks for a token it issued on every repository request, which allows only what it was issued for
(`access`). A request it doesn't know is given back as
None, for the caller to keep and answer 404.
"""

import base64
import difflib
import gzip
import hashlib
import io
import json
import secrets
import tarfile
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl, urlsplit

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.branch_writer import blob_id
from tests.fakes.github.access.conftest import (
    NOT_GRANTED,
    Access,
    graphql_refusal,
    is_granted,
    refusal,
)

HOST = "api.github.com"
ARCHIVE_HOST = "codeload.github.com"
NOT_FOUND = Reply(404, b'{"message": "Not Found"}')
TOKEN_LIFETIME = timedelta(hours=1)
# The app that runs every required check, as the branch's rule names it.
CHECKS_APP = 15368
# What GitHub gives, and takes, for a ref that isn't there.
NO_COMMIT = "0" * 40


# Every archive's one folder.
ARCHIVE_FOLDER = "made-up-owner-a-web-0123456"


def archive_entry(path, mode="100644", content=b"", **changed):
    """One entry of GitHub's archive for a file, a symlink, or, for the mode `040000`, a folder."""
    member = tarfile.TarInfo(f"{ARCHIVE_FOLDER}/{path}")
    if mode == "040000":
        member.type = tarfile.DIRTYPE
    elif mode == "120000":
        member.type, member.linkname = tarfile.SYMTYPE, content.decode()
    else:
        member.size, member.mode = len(content), 0o664
    for name, value in changed.items():
        setattr(member, name, value)
    return member, content if member.isreg() else b""


def archive_of(files, *more):
    """GitHub's archive of `files`, each path's mode and content, with the entries `more` added:
    a comment in a global header, then one folder that holds each file."""
    entries = [archive_entry("", "040000", name=ARCHIVE_FOLDER)]
    entries += [archive_entry(path, mode, content) for path, (mode, content) in files.items()]
    packed = io.BytesIO()
    with tarfile.open(
        fileobj=packed, mode="w", format=tarfile.PAX_FORMAT, pax_headers={"comment": "made-up"}
    ) as tar:
        for member, content in [*entries, *more]:
            tar.addfile(member, io.BytesIO(content))
    return gzip.compress(packed.getvalue(), compresslevel=1)


def json_reply(status, body):
    return Reply(status, json.dumps(body).encode())


@dataclass
class Repository:
    """One repository: blobs, trees (each path's mode and blob), commits (each tree, parents, and
    message), branches, and pull requests.

    Its default branch is protected: it requires the checks in `required`, strictly, and a pull
    request unless `by_pull_request` is False. Nothing moves it to a commit those checks haven't
    passed on, by any of GitHub's ways, and with a pull request required, nothing moves it but a
    pull request's merge. `conclusions` gives each commit its checks' conclusion, or None for checks
    that haven't completed. A commit that isn't there has the conclusion `ci`, what the member's own
    checks come to on any commit, or, with no `ci`, no check at all."""

    owner: str
    name: str
    default: str = "main"
    required: tuple[str, ...] = ("tests",)
    by_pull_request: bool = True
    conclusions: dict = field(default_factory=dict)
    ci: str | None = None
    blobs: dict = field(default_factory=dict)
    trees: dict = field(default_factory=dict)
    commits: dict = field(default_factory=dict)
    branches: dict = field(default_factory=dict)
    pulls: dict = field(default_factory=dict)

    @property
    def full_name(self):
        return f"{self.owner}/{self.name}"

    @property
    def node_id(self):
        return f"R_{self.owner}_{self.name}"

    def blob(self, content):
        sha = blob_id(content)
        self.blobs[sha] = content
        return sha

    def tree(self, entries):
        sha = _object_id("tree", json.dumps(sorted(entries.items())).encode())
        self.trees[sha] = dict(entries)
        return sha

    def commit(self, tree, parents, message):
        made = json.dumps([tree, list(parents), message, secrets.token_hex(8)]).encode()
        sha = _object_id("commit", made)
        self.commits[sha] = {"tree": tree, "parents": list(parents), "message": message}
        return sha

    def commit_files(self, files, message="the first commit"):
        """A commit with no parent holding `files`, each path's mode and content."""
        entries = {path: (mode, self.blob(content)) for path, (mode, content) in files.items()}
        return self.commit(self.tree(entries), [], message)

    def files_at(self, commit):
        tree = self.trees[self.commits[commit]["tree"]]
        return {path: (mode, self.blobs[sha]) for path, (mode, sha) in tree.items()}

    def refuses(self, branch, commit, *, merge=False):
        """Why the default branch's rule refuses to move `branch` to `commit`, by the merge of a
        pull request or not, in GitHub's words; None when it doesn't."""
        if branch != self.default:
            return None
        if self.by_pull_request and not merge:
            return "Changes must be made through a pull request."
        if self.required and self.checked(commit) != ["success"]:
            return "Required status check is expected."
        return None

    def checked(self, commit):
        """The conclusion of the checks on `commit`, or nothing when it has none."""
        if commit in self.conclusions:
            return [self.conclusions[commit]]
        return [] if self.ci is None else [self.ci]

    def ancestors(self, commit):
        """`commit` and every commit before it."""
        seen, waiting = [], [commit]
        while waiting:
            each = waiting.pop(0)
            if each not in seen:
                seen.append(each)
                waiting.extend(self.commits[each]["parents"])
        return seen


def _object_id(kind, content):
    return hashlib.sha1(f"{kind} {len(content)}\0".encode() + content).hexdigest()


class GitHub:
    """The repositories it holds, the tokens it issued, each with its `Access`, and every request
    asked, as a method and a path."""

    def __init__(self, *repositories):
        self.repositories = {each.full_name: each for each in repositories}
        self.tokens = {}
        self.archive_tokens = set()
        self.asked = []
        self._lock = threading.Lock()

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        parts = urlsplit(url)
        with self._lock:
            self.asked.append((method, parts.path))
            if parts.hostname == ARCHIVE_HOST:
                return self._archive(parts, headers)
            given = json.loads(body) if body else {}
            if parts.path.startswith("/app/installations/") and method == "POST":
                return self._installation_token(given)
            access = self.tokens.get(headers.get("Authorization", "").removeprefix("Bearer "))
            if (method, parts.path) == ("POST", "/graphql"):
                return self._graphql(given["variables"], access)
            names = parts.path.strip("/").split("/", 3)
            repository = self.repositories.get("/".join(names[1:3]))
            asked = names[3] if len(names) > 3 else ""
            refused = refusal(access, "/".join(names[1:3]), method, asked)
            if refused is not None:
                return refused
            if names[0] != "repos" or repository is None:
                return NOT_FOUND
            if method == "GET" and asked.startswith("tarball/"):
                return self._archives_address(repository, asked.removeprefix("tarball/"))
            query = dict(parse_qsl(parts.query))
            return _Answers(repository, headers).answer(method, asked, query, given)

    def _archives_address(self, repository, commit):
        """A redirect to the archive's address on the archive host, with a token of its own."""
        token = secrets.token_urlsafe(27)
        self.archive_tokens.add(token)
        path = f"{repository.full_name}/legacy.tar.gz/{commit}"
        return Reply(302, b"", f"https://{ARCHIVE_HOST}/{path}?token={token}")

    def _archive(self, parts, headers):
        """The archive, for a token an address held, and no other credential."""
        token = dict(parse_qsl(parts.query)).get("token")
        if "Authorization" in headers or token not in self.archive_tokens:
            return NOT_FOUND
        owner, name, _, commit = parts.path.strip("/").split("/")
        return Reply(200, archive_of(self.repositories[f"{owner}/{name}"].files_at(commit)))

    def _installation_token(self, asked):
        if not is_granted(asked["permissions"]):
            return NOT_GRANTED
        token = "ghs_" + secrets.token_urlsafe(27)
        [name] = asked["repositories"]
        [repository] = [each for each in self.repositories.values() if each.name == name]
        self.tokens[token] = Access(frozenset({repository.full_name}), asked["permissions"])
        expires = (datetime.now(UTC) + TOKEN_LIFETIME).isoformat().replace("+00:00", "Z")
        return json_reply(
            201,
            {
                "token": token,
                "expires_at": expires,
                "permissions": asked["permissions"],
                "repositories": [{"full_name": repository.full_name, "name": name}],
            },
        )

    def _graphql(self, variables, access):
        """The repository's node id and default branch, or `updateRefs`, which makes, moves, or
        deletes each branch only while it's at the commit given, zeros for no branch, and only as
        the default branch's rule allows."""
        if "input" not in variables:
            named = f"{variables['owner']}/{variables['name']}"
            refused = graphql_refusal(access, named, writes=False)
            if refused is not None:
                return refused
            repository = self.repositories[named]
            node = {"id": repository.node_id, "defaultBranchRef": {"name": repository.default}}
            return json_reply(200, {"data": {"repository": node}})
        given = variables["input"]
        [repository] = [
            each for each in self.repositories.values() if each.node_id == given["repositoryId"]
        ]
        refused = graphql_refusal(access, repository.full_name, writes=True)
        if refused is not None:
            return refused
        for update in given["refUpdates"]:
            branch = update["name"].removeprefix("refs/heads/")
            if repository.branches.get(branch, NO_COMMIT) != update["beforeOid"]:
                return _refused("STALE_DATA", "the ref isn't at the commit given")
            why = repository.refuses(branch, update["afterOid"])
            if why is not None:
                return _refused("UNPROCESSABLE", why)
            if update["afterOid"] == NO_COMMIT:
                del repository.branches[branch]
            else:
                repository.branches[branch] = update["afterOid"]
        return json_reply(200, {"data": {"updateRefs": {"clientMutationId": None}}})


def _refused(kind, message):
    """GitHub's GraphQL refusal of an `updateRefs`."""
    error = {"type": kind, "message": message}
    return json_reply(200, {"data": {"updateRefs": None}, "errors": [error]})


class _Answers:
    """One request's answer, from one repository's state."""

    def __init__(self, repository, headers):
        self.r = repository
        self.raw = "raw" in headers.get("Accept", "")

    def answer(self, method, asked, query, given):
        for (verb, start), answer in self._routes().items():
            if method == verb and (
                asked == start or start.endswith("/") and asked.startswith(start)
            ):
                return answer(asked.removeprefix(start), query, given)
        return None

    def _routes(self):
        default = self.r.default
        return {
            ("GET", ""): lambda rest, query, given: self._repository(),
            ("GET", "git/ref/heads/"): lambda rest, query, given: self._ref(rest),
            ("POST", "git/refs"): lambda rest, query, given: self._new_ref(given),
            ("PATCH", "git/refs/heads/"): lambda rest, query, given: self._move(rest, given),
            ("GET", "git/commits/"): lambda rest, query, given: self._git_commit(rest),
            ("POST", "git/commits"): lambda rest, query, given: self._new_commit(given),
            ("GET", "git/trees/"): lambda rest, query, given: self._tree(rest),
            ("POST", "git/trees"): lambda rest, query, given: self._new_tree(given),
            ("GET", "git/blobs/"): lambda rest, query, given: self._blob(rest),
            ("POST", "git/blobs"): lambda rest, query, given: self._new_blob(given),
            ("GET", "contents/"): lambda rest, query, given: self._contents(rest, query["ref"]),
            ("GET", "compare/"): lambda rest, query, given: self._compare(*rest.split("...")),
            ("GET", "commits/"): lambda rest, query, given: self._commit_or_runs(rest, query),
            ("GET", "actions/runs"): lambda rest, query, given: self._workflow_runs(query),
            ("GET", f"branches/{default}"): lambda rest, query, given: json_reply(
                200, {"name": default, "protected": True}
            ),
            ("GET", f"branches/{default}/protection"): lambda rest, query, given: json_reply(
                200, self._protection()
            ),
            (
                "GET",
                f"branches/{default}/protection/required_status_checks",
            ): lambda rest, query, given: json_reply(200, self._required()),
            ("POST", "pulls"): lambda rest, query, given: self._open(given),
            ("GET", "pulls"): lambda rest, query, given: self._pulls(query),
            ("GET", "pulls/"): lambda rest, query, given: self._pull_or_404(int(rest)),
            ("PUT", "pulls/"): lambda rest, query, given: self._merge(rest, given),
        }

    def _repository(self):
        return json_reply(200, {"full_name": self.r.full_name, "default_branch": self.r.default})

    def _ref(self, branch):
        if branch not in self.r.branches:
            return NOT_FOUND
        target = {"type": "commit", "sha": self.r.branches[branch], "url": "https://made-up"}
        return json_reply(200, {"ref": f"refs/heads/{branch}", "object": target})

    def _new_ref(self, given):
        branch = given["ref"].removeprefix("refs/heads/")
        if branch in self.r.branches:
            return json_reply(422, {"message": "Reference already exists"})
        self.r.branches[branch] = given["sha"]
        return Reply(201, self._ref(branch).body)

    def _move(self, branch, given):
        if branch not in self.r.branches:
            return json_reply(422, {"message": "Reference does not exist"})
        forward = self.r.branches[branch] in self.r.ancestors(given["sha"])
        if not forward and not given.get("force"):
            return json_reply(422, {"message": "Update is not a fast forward"})
        why = self.r.refuses(branch, given["sha"])
        if why is not None:
            return json_reply(422, {"message": why})
        self.r.branches[branch] = given["sha"]
        return self._ref(branch)

    def _git_commit(self, sha):
        if sha not in self.r.commits:
            return NOT_FOUND
        commit = self.r.commits[sha]
        return json_reply(
            200,
            {
                "sha": sha,
                "tree": {"sha": commit["tree"]},
                "parents": [{"sha": parent} for parent in commit["parents"]],
                "message": commit["message"],
            },
        )

    def _new_commit(self, given):
        sha = self.r.commit(given["tree"], given["parents"], given["message"])
        return Reply(201, self._git_commit(sha).body)

    def _tree(self, sha):
        sha = self.r.commits[sha]["tree"] if sha in self.r.commits else sha
        if sha not in self.r.trees:
            return NOT_FOUND
        entries = [
            {
                "path": path,
                "mode": mode,
                "type": "blob",
                "sha": blob,
                "size": len(self.r.blobs[blob]),
            }
            for path, (mode, blob) in sorted(self.r.trees[sha].items())
        ]
        return json_reply(200, {"sha": sha, "tree": entries, "truncated": False})

    def _new_tree(self, given):
        base = given.get("base_tree")
        entries = dict(self.r.trees[base]) if base else {}
        for each in given["tree"]:
            if "content" in each:
                entries[each["path"]] = (each["mode"], self.r.blob(each["content"].encode()))
            elif each.get("sha") is None:
                entries.pop(each["path"], None)
            else:
                entries[each["path"]] = (each["mode"], each["sha"])
        return Reply(201, self._tree(self.r.tree(entries)).body)

    def _blob(self, sha):
        if sha not in self.r.blobs:
            return NOT_FOUND
        if self.raw:
            return Reply(200, self.r.blobs[sha])
        content = base64.b64encode(self.r.blobs[sha]).decode()
        return json_reply(200, {"sha": sha, "content": content, "encoding": "base64"})

    def _new_blob(self, given):
        content = given["content"]
        raw = base64.b64decode(content) if given.get("encoding") == "base64" else content.encode()
        return json_reply(201, {"sha": self.r.blob(raw)})

    def _contents(self, path, ref):
        commit = self.r.branches.get(ref, ref)
        files = self.r.files_at(commit) if commit in self.r.commits else {}
        if path not in files:
            return NOT_FOUND
        raw = files[path][1]
        return json_reply(
            200,
            {
                "type": "file",
                "encoding": "base64",
                "size": len(raw),
                "name": path.rsplit("/", 1)[-1],
                "path": path,
                "sha": blob_id(raw),
                "content": base64.encodebytes(raw).decode(),
            },
        )

    def _compare(self, base, head):
        base, head = self.r.branches.get(base, base), self.r.branches.get(head, head)
        if base not in self.r.commits or head not in self.r.commits:
            return NOT_FOUND
        merge_base = next(each for each in self.r.ancestors(head) if each in self.r.ancestors(base))
        status = {base: "ahead", head: "behind"}.get(merge_base, "diverged")
        status = "identical" if base == head else status
        before, after = self.r.files_at(merge_base), self.r.files_at(head)
        files = [
            _changed(path, before.get(path), after.get(path))
            for path in sorted(set(before) | set(after))
            if before.get(path) != after.get(path)
        ]
        return json_reply(
            200,
            {
                "status": status,
                "merge_base_commit": {"sha": merge_base},
                "files": files,
                "commits": [{"sha": head}],
            },
        )

    def _commit_or_runs(self, rest, query):
        sha, _, runs = rest.partition("/")
        if sha not in self.r.commits:
            return NOT_FOUND
        if runs != "check-runs":
            commit = self.r.commits[sha]
            body = {"sha": sha, "commit": {"tree": {"sha": commit["tree"]}}}
            return json_reply(200, body | {"parents": [{"sha": p} for p in commit["parents"]]})
        named = [name for name in self.r.required if name == query["check_name"]]
        listed = [_run(sha, name, given) for name in named for given in self.r.checked(sha)]
        return json_reply(200, {"total_count": len(listed), "check_runs": listed})

    def _workflow_runs(self, query):
        listed = [_run(query["head_sha"], "CI") for _ in self.r.checked(query["head_sha"])]
        return json_reply(200, {"total_count": len(listed), "workflow_runs": listed})

    def _protection(self):
        protection = {"required_status_checks": self._required()}
        if self.r.by_pull_request:
            reviews = {"required_approving_review_count": 0}
            protection["required_pull_request_reviews"] = reviews
        return protection

    def _required(self):
        names = list(self.r.required)
        checks = [{"context": name, "app_id": CHECKS_APP} for name in names]
        return {"strict": True, "contexts": names, "checks": checks}

    def _open(self, given):
        number = len(self.r.pulls) + 1
        self.r.pulls[number] = {"head": given["head"], "base": given["base"], "merged": None}
        return json_reply(201, self._pull(number))

    def _pulls(self, query):
        head = query["head"].partition(":")[2]
        return json_reply(
            200,
            [
                self._pull(number)
                for number, pull in self.r.pulls.items()
                if (pull["head"], pull["base"]) == (head, query["base"])
            ],
        )

    def _pull_or_404(self, number):
        return json_reply(200, self._pull(number)) if number in self.r.pulls else NOT_FOUND

    def _pull(self, number):
        pull = self.r.pulls[number]
        merged = pull["merged"]
        return {
            "number": number,
            "state": "closed" if merged else "open",
            "merged": merged is not None,
            "merged_at": "2026-12-16T00:00:00Z" if merged else None,
            "merge_commit_sha": merged,
            "head": {"ref": pull["head"], "sha": self.r.branches.get(pull["head"])},
            "base": {"ref": pull["base"]},
        }

    def _merge(self, rest, given):
        """A merge commit of the pull request's head onto its base, when the head is the commit
        given and the base is behind it, as strict required checks need."""
        pull = self.r.pulls[int(rest.removesuffix("/merge"))]
        head, base = self.r.branches[pull["head"]], self.r.branches[pull["base"]]
        if given["sha"] != head:
            return json_reply(409, {"message": "Head branch was modified"})
        if base not in self.r.ancestors(head):
            return json_reply(405, {"message": "Head branch is out of date"})
        why = self.r.refuses(pull["base"], head, merge=True)
        if why is not None:
            return json_reply(405, {"message": why})
        merged = self.r.commit(self.r.commits[head]["tree"], [base, head], "Merge pull request")
        self.r.branches[pull["base"]] = merged
        pull["merged"] = merged
        return json_reply(200, {"sha": merged, "merged": True, "message": "merged"})


def _changed(path, before, after):
    status = "added" if before is None else "removed" if after is None else "modified"
    old = [] if before is None else before[1].decode().splitlines()
    new = [] if after is None else after[1].decode().splitlines()
    lines = list(difflib.unified_diff(old, new, lineterm=""))[2:]
    return {"filename": path, "status": status, "patch": "\n".join(lines)}


def _run(sha, name, conclusion="success"):
    """A run by the app the branch's rule names, as GitHub's check runs name their app; one with no
    `conclusion` is still running."""
    status = "in_progress" if conclusion is None else "completed"
    run = {"id": 1, "name": name, "head_sha": sha, "status": status, "conclusion": conclusion}
    return run | {"app": {"id": CHECKS_APP}}
