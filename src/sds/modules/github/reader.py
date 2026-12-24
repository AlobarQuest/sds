"""The GitHub reader: one repository's reads, each the answer, not there, or couldn't check.

It sends only GETs, through the outbound guard, with its permit for its one repository's paths on
GitHub's API host, and, for the default branch's head, one GET of the repository itself on the
permit for exactly that; it has no method that writes. Each read takes only the commits, names, and
numbers its caller gives. The token goes only into the Authorization header, and is scrubbed from
every reason.

Not there is given only where GitHub's reply proves absence. A 404 alone never does: GitHub gives
it both for what's absent and for what the token can't see.

A check run is read from GitHub's check runs for a commit. The token needs read access to checks
there; without it GitHub answers 403, which is couldn't check.

A candidate's changed lines are read from the same comparison as the files it changed, and each
file's patch is kept line by line, each hunk header as one marker without its line numbers, which
shift whenever the base moves. A file GitHub sends without its patch is couldn't check.

A commit's file modes are read from GitHub's tree for that commit, whole: first the commit, for
its tree's sha, then that tree with `recursive=1`. Each asked path is given its mode, or no mode
when the tree doesn't hold it. A reply for another commit or tree, a tree GitHub cut short, an entry
of another shape or of a mode git doesn't give a tree entry, and a path listed twice are each
couldn't check, with a reason that never repeats a path or a mode.

The default branch's name is read in one GET of the repository itself. Its head is read in two: the
repository, for that name, then that branch's ref, for its commit. A name that holds the token is
couldn't check before it's given out or put in a path.

npm's manifest is read from the repository's root, whole, as its UTF-8 text, from GitHub's
contents reply, or, when it's over 1 MB, from its git blob, up to a cap (`whole_file`). A 404 for it
is not there only once GitHub shows the commit exists, as for an empty list of check runs; any other
reply is couldn't check. The text is the answer's value, never in its question or reason.

A dependency's locked version is read from npm's lock file at the repository's root, whole, as the
manifest is. An entry that names another dependency, as an npm alias's does, is couldn't check. Many
dependencies' versions are read from one read of it, and so is everything it installs
(`installed`). A file that was read and can't be used as it is
is a couldn't check that says so (`answers.Unusable`).

Whether a file is at the repository's root at a commit is read from GitHub's contents reply for
it, by its type and path alone; its content isn't read. A 404 is not there only once GitHub shows
the commit exists. A branch's protection is read whole, for its rule, the checks it requires, and
whether it requires a review, with what the repository's rulesets add to it (`branch_ruleset`).

The check runs a pushed branch got are read from the commit's check suites, since a commit can hold
another branch's runs too: only a suite GitHub names that branch for counts, and its runs are read
by the suite. The runs of another app than GitHub Actions in a suite that doesn't count are given
apart, since such an app can report once for a commit, whatever branches are at it.

A read's couldn't check holds GitHub's HTTP status where GitHub answered with one the read
doesn't take, never GitHub's body.
"""

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Final
from urllib.parse import quote

from sds.checks.json_object import object_from
from sds.identity_and_secrets.outbound import NoAnswer, Outbound, Permit, Reply, seconds
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.modules.github import replies
from sds.modules.github.answers import CouldntCheck, GitHubAnswer, Read, Unusable
from sds.modules.github.branch_rule import (
    NO_RULE,
    BranchRule,
    Listed,
    Protection,
    is_protected,
    listed,
    protection_of,
    required_checks_of,
    rule_of,
)
from sds.modules.github.branch_ruleset import RequiredCheck, Ruleset, ruleset_of
from sds.modules.github.default_branch import (
    HEAD_ASKED,
    HOLDS_THE_TOKEN,
    a_default_branch,
    default_branch_text,
    ref_commit,
)
from sds.modules.github.dependency_name import a_dependency_name
from sds.modules.github.installed import DIRECT, Installed, installed_in
from sds.modules.github.repository import (
    API_HOST,
    Repository,
    a_branch,
    a_check_name,
    a_commit,
    a_count,
    permit_for,
    permit_for_the_repository,
)
from sds.modules.github.whole_file import FILE, file_text

PAGE_SIZE: Final = 100
BRANCH_ASKED: Final = "the default branch's name"
HEADERS: Final = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "sds-github-reader/1",
}
# How a comparison of `ancestor...descendant` says whether the first is an ancestor of the second,
# and which of the two its merge base has to be for the status to agree with itself.
ANCESTRY: Final = {"ahead": True, "identical": True, "behind": False, "diverged": False}
# A comparison's file statuses, from GitHub's REST reference for comparing two commits.
FILE_STATUSES: Final = frozenset(
    {"added", "removed", "modified", "changed", "copied", "renamed", "unchanged"}
)
# GitHub's REST reference: a comparison lists at most 300 files, and gives no count of the rest.
FILE_LIMIT: Final = 300
# GitHub's REST reference (https://docs.github.com/en/rest/commits/commits#compare-two-commits):
# "the list of changed files is only shown on the first page of results". So the files read asks
# for that page, with one commit on it, since the commits listed are never used.
FIRST_PAGE: Final = (("page", "1"), ("per_page", "1"))
# A patch's hunk header, kept as this one marker. GitHub's patch is a unified diff: a hunk header,
# then lines that each start with one of LINE_STARTS (`\` is "No newline at end of file").
HUNK: Final = "@@"
HUNK_HEADER: Final = re.compile(r"@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@")
LINE_STARTS: Final = frozenset({"+", "-", " ", "\\"})
CONTENTS: Final = "contents"
# npm's lock file at a repository's root, the key that maps each install path to what it locks, and
# the lock file versions that key is in.
LOCK_FILE: Final = "package-lock.json"
# A file's name at a repository's root, for the file read: no slash, and no dot first, so it's
# never `.` or `..` or a dotfile.
ROOT_FILE: Final = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]*")
# npm's manifest at a repository's root.
MANIFEST: Final = "package.json"
ENTRIES_KEY: Final = "packages"
LOCK_FILE_VERSIONS: Final = frozenset({2, 3})
# Why a lock file that locks no version for a dependency the manifest names can't be used.
NO_ENTRY: Final = "the lock file has no entry for a direct dependency"
# git's modes for a tree entry: a file, an executable file, a symbolic link, a submodule, and a
# directory. GitHub's REST reference lists the same five for a tree's `mode`
# (https://docs.github.com/en/rest/git/trees#create-a-tree).
TREE_MODES: Final = frozenset({"100644", "100755", "120000", "160000", "040000"})
# GitHub's own app for its Actions, by the name in its address. Another app's suite can stay queued
# for good with no run, since GitHub makes one for each app that asks for them.
ACTIONS: Final = "github-actions"
# GitHub's status for a check run or a check suite that ended.
COMPLETED: Final = "completed"


@dataclass(frozen=True)
class FileChange:
    """One file a candidate changed, and its patch's lines in order, each hunk header as `HUNK`.

    `previous_path` is a rename's old path, and None for every other status.
    """

    status: str
    path: str
    previous_path: str | None
    lines: tuple[str, ...]


@dataclass(frozen=True)
class FileMode:
    """One path's mode at a commit, or None when the commit's tree doesn't hold the path."""

    path: str
    mode: str | None


@dataclass(frozen=True)
class CheckRun:
    """How every check run of one name at one commit stands, each agreeing with the others, and
    the apps that ran them, by id; None for a run GitHub names no app for."""

    name: str
    status: str
    conclusion: str | None
    apps: frozenset[int | None]


@dataclass(frozen=True)
class BranchRuns:
    """The check runs a commit has for one branch, each as it stands, and whether GitHub Actions is
    `starting` more: a suite of its for the branch isn't completed and has no run yet. `suites`
    names each suite the commit has for the branch. `elsewhere` holds the runs of an app other than
    GitHub Actions in the suites that didn't count."""

    runs: tuple[CheckRun, ...]
    starting: bool
    suites: frozenset[int] = frozenset()
    elsewhere: tuple[CheckRun, ...] = ()


@dataclass(frozen=True)
class WorkflowRun:
    id: int
    name: str
    status: str
    conclusion: str | None


@dataclass(frozen=True)
class PullRequest:
    """A merge commit is given only once merged; before that GitHub's is a test merge."""

    number: int
    state: str
    merged: bool
    head_commit: str
    merge_commit: str | None


class GitHubReader:
    def __init__(
        self, repository: Repository, token: SecretValue, outbound: Outbound, *, timeout: float
    ) -> None:
        if not isinstance(repository, Repository) or not isinstance(token, SecretValue):
            raise ValueError("a reader takes one repository and its token as a secret's value")
        self._repository = repository
        self._token = token
        self._outbound = outbound
        self._timeout = seconds(timeout)
        self._permit = permit_for(repository)

    def __repr__(self) -> str:
        return f"GitHubReader({self._repository.owner}/{self._repository.name})"

    def check_run(self, commit: str, name: str, *, page_limit: int) -> GitHubAnswer[CheckRun]:
        """How the check runs named `name` at `commit` stand, if they all agree.

        Not there: GitHub lists none, at a commit it shows exists. Check runs of the same name
        that disagree are couldn't check, since picking one could pass a failing check.
        """
        a_commit(commit)
        a_check_name(name)
        a_count(page_limit, "a page limit")
        query = (("check_name", name), ("filter", "latest"))

        asked = f"check run {name} at {commit}"

        def read() -> GitHubAnswer[CheckRun]:
            path = f"commits/{commit}/check-runs"
            found = [
                _check_run(run, commit, name)
                for run in self._pages(path, query, "check_runs", page_limit)
            ]
            if not found:
                self._prove_commit(commit)
                return GitHubAnswer(asked, Read.NOT_THERE)
            if len({(run.status, run.conclusion) for run in found}) > 1:
                raise CouldntCheck(f"the {len(found)} check runs named {name} disagree")
            apps = frozenset().union(*(run.apps for run in found))
            return GitHubAnswer(asked, Read.THE_ANSWER, replace(found[0], apps=apps))

        return self._answer(asked, read)

    def runs_on_branch(
        self,
        commit: str,
        branch: str,
        *,
        page_limit: int,
        besides: frozenset[int] = frozenset(),
    ) -> GitHubAnswer[BranchRuns]:
        """The check runs `commit` has for the branch `branch`, each suite's latest, `besides` the
        suites it names, which don't count. Never not there: none is the answer, with no run."""
        a_commit(commit)
        a_branch(branch)
        a_count(page_limit, "a page limit")
        asked = f"the check runs of {branch} at {commit}"

        def read() -> GitHubAnswer[BranchRuns]:
            path = f"commits/{commit}/check-suites"
            runs: list[CheckRun] = []
            elsewhere: list[CheckRun] = []
            suites: set[int] = set()
            starting = False
            for suite in self._pages(path, (), "check_suites", page_limit):
                if replies.commit(suite, "head_sha") != commit:
                    raise CouldntCheck("GitHub listed a check suite at another commit")
                number = replies.whole_number(suite, "id")
                for_the_branch = replies.field(suite, "head_branch") == branch
                if for_the_branch:
                    suites.add(number)
                counts = for_the_branch and number not in besides
                if not counts and _is_actions(suite):
                    continue
                own = self._pages(
                    f"check-suites/{number}/check-runs",
                    (("filter", "latest"),),
                    "check_runs",
                    page_limit,
                )
                found = [_check_run(run, commit, replies.text(run, "name")) for run in own]
                if counts:
                    runs += found
                    starting = starting or (not own and _is_starting(suite))
                else:
                    elsewhere += found
            read_whole = BranchRuns(tuple(runs), starting, frozenset(suites), tuple(elsewhere))
            return GitHubAnswer(asked, Read.THE_ANSWER, read_whole)

        return self._answer(asked, read)

    def is_ancestor(self, ancestor: str, descendant: str) -> GitHubAnswer[bool]:
        """Whether `ancestor` is an ancestor of `descendant`, or is it. Never not there."""
        a_commit(ancestor)
        a_commit(descendant)

        asked = f"whether {ancestor} is an ancestor of {descendant}"

        def read() -> GitHubAnswer[bool]:
            body = self._get(f"compare/{ancestor}...{descendant}", ())
            return GitHubAnswer(asked, Read.THE_ANSWER, _ancestry(body, ancestor, descendant))

        return self._answer(asked, read)

    def files_changed(self, base: str, candidate: str) -> GitHubAnswer[frozenset[str]]:
        """Every path `candidate` adds, changes, or deletes from `base`. Never not there.

        A rename gives its old and new path. `base` has to be `candidate` or an ancestor of it,
        so that the comparison's files are what `candidate` changed; anything else, and a list as
        long as GitHub's limit, is couldn't check. The read asks for the comparison's first page,
        the only page GitHub documents as listing the whole comparison's files.
        """
        a_commit(base)
        a_commit(candidate)

        asked = f"the files {candidate} changed from {base}"

        def read() -> GitHubAnswer[frozenset[str]]:
            files = self._compared_files(base, candidate)
            paths = frozenset(path for listed in files for path in _paths(listed))
            return GitHubAnswer(asked, Read.THE_ANSWER, paths)

        return self._answer(asked, read)

    def lines_changed(self, base: str, candidate: str) -> GitHubAnswer[tuple[FileChange, ...]]:
        """Each file `candidate` changed from `base`, with its patch's lines. Never not there.

        Read from the same comparison as `files_changed`, with the same couldn't check cases. A
        file GitHub sends without its patch, as it does for a binary file or a large change, is
        couldn't check too. Files are given sorted by path, so the same reply gives the same answer.
        """
        a_commit(base)
        a_commit(candidate)

        asked = f"the lines {candidate} changed from {base}"

        def read() -> GitHubAnswer[tuple[FileChange, ...]]:
            files = self._compared_files(base, candidate)
            changes = sorted((_file_change(listed) for listed in files), key=_by_path)
            return GitHubAnswer(asked, Read.THE_ANSWER, tuple(changes))

        return self._answer(asked, read)

    def file_modes(self, commit: str, paths: Iterable[str]) -> GitHubAnswer[tuple[FileMode, ...]]:
        """Each of `paths`' mode at `commit`, sorted by path. Never not there.

        Read from `commit`'s whole tree. A path the tree doesn't hold is given no mode; a tree
        GitHub cut short is couldn't check, since a path it left out would read as not held.
        """
        a_commit(commit)
        asked_paths = _paths_asked(paths)

        asked = f"the modes of files at {commit}"

        def read() -> GitHubAnswer[tuple[FileMode, ...]]:
            tree = self._tree_of(commit)
            body = self._get(f"git/trees/{tree}", (("recursive", "1"),))
            if replies.commit(body, "sha") != tree:
                raise CouldntCheck("GitHub answered for another tree")
            if replies.flag(body, "truncated"):
                raise CouldntCheck("GitHub's tree was cut short, and may leave files out")
            modes = _modes(replies.items(body, "tree"))
            found = (FileMode(path, modes.get(path)) for path in sorted(asked_paths))
            return GitHubAnswer(asked, Read.THE_ANSWER, tuple(found))

        return self._answer(asked, read)

    def locked_version(self, commit: str, name: str) -> GitHubAnswer[str]:
        """The version npm's lock file at the repository's root locks for the direct dependency
        `name` at `commit`.

        The version is the one at `node_modules/<name>`, where npm installs a direct dependency.
        npm can also hoist a dependency's own dependency there; this read doesn't tell the two
        apart. Not there: the lock file, read whole, has no entry at that path. A copy nested under
        another dependency doesn't count. The version is the entry's text, not parsed or compared.
        """
        a_commit(commit)
        a_dependency_name(name)

        asked = f"the version locked for {name} at {commit}"

        def read() -> GitHubAnswer[str]:
            version = _locked_in(self._lock_at(commit), name)
            if version is None:
                return GitHubAnswer(asked, Read.NOT_THERE)
            return GitHubAnswer(asked, Read.THE_ANSWER, version)

        return self._answer(asked, read)

    def locked_versions(self, commit: str, names: Iterable[str]) -> GitHubAnswer[dict[str, str]]:
        """The version npm's lock file at the repository's root locks for each direct dependency
        `names` names, at `commit`, from one read of the lock file, as `locked_version` reads each.
        A name the lock file has no entry for is couldn't check: the versions are read whole.
        Not there: GitHub answers 404 for the lock file, at a commit it shows exists."""
        a_commit(commit)
        asked_names = sorted({a_dependency_name(name) for name in _names_asked(names)})

        asked = f"the versions locked for the direct dependencies at {commit}"

        def read() -> GitHubAnswer[dict[str, str]]:
            contents = self._root_file(commit, LOCK_FILE)
            if contents is None:
                return GitHubAnswer(asked, Read.NOT_THERE)
            versions = _versions_in(self._lock_entries(contents), asked_names)
            return GitHubAnswer(asked, Read.THE_ANSWER, versions)

        return self._answer(asked, read)

    def installed(self, commit: str, names: Iterable[str]) -> GitHubAnswer[Installed]:
        """Every dependency npm's lock file at the repository's root installs at `commit`, from one
        read of it, where the manifest names `names` as direct (`installed_in`).
        Not there: GitHub answers 404 for the lock file, at a commit it shows exists."""
        a_commit(commit)
        asked_names = frozenset(a_dependency_name(name) for name in _names_asked(names))

        asked = f"what npm's lock file installs at {commit}"

        def read() -> GitHubAnswer[Installed]:
            contents = self._root_file(commit, LOCK_FILE)
            if contents is None:
                return GitHubAnswer(asked, Read.NOT_THERE)
            installs = installed_in(self._lock_entries(contents), asked_names)
            return GitHubAnswer(asked, Read.THE_ANSWER, installs)

        return self._answer(asked, read)

    def manifest_text(self, commit: str) -> GitHubAnswer[str]:
        """npm's manifest at the repository's root at `commit`, as its text, read whole.

        Not there: GitHub answers 404 for the manifest, at a commit it shows exists.
        The text is the answer's value only; its question and any reason never hold it.
        """
        a_commit(commit)

        asked = f"npm's manifest at {commit}"

        def read() -> GitHubAnswer[str]:
            contents = self._root_file(commit, MANIFEST)
            if contents is None:
                return GitHubAnswer(asked, Read.NOT_THERE)
            text = file_text(contents, MANIFEST, "the manifest", self._blob)
            return GitHubAnswer(asked, Read.THE_ANSWER, text)

        return self._answer(asked, read)

    def pull_request(self, number: int) -> GitHubAnswer[PullRequest]:
        """A pull request's state, head commit, and merge commit. Never not there."""
        a_count(number, "a pull request's number")

        asked = f"pull request {number}"

        def read() -> GitHubAnswer[PullRequest]:
            body = self._get(f"pulls/{number}", ())
            if replies.whole_number(body, "number") != number:
                raise CouldntCheck("GitHub answered for another pull request")
            state = replies.one_of(body, "state", frozenset({"open", "closed"}))
            merged = replies.flag(body, "merged")
            if merged and state != "closed":
                raise CouldntCheck("GitHub says the pull request merged but is still open")
            head = replies.commit(replies.field(body, "head"), "sha")
            merge = replies.commit(body, "merge_commit_sha") if merged else None
            value = PullRequest(number, state, merged, head, merge)
            return GitHubAnswer(asked, Read.THE_ANSWER, value)

        return self._answer(asked, read)

    def branch_rule(self, branch: str) -> GitHubAnswer[BranchRule]:
        """Whether `branch` requires a pull request, and refuses one that's behind it
        (`branch_rule`). Never not there: a protected branch whose protection can't be read is
        couldn't check, never "no rule"."""
        a_branch(branch)
        asked = f"the rule on {branch}"

        def read() -> GitHubAnswer[BranchRule]:
            protection = self._protection(branch)
            rule = NO_RULE if protection is None else rule_of(protection)
            return GitHubAnswer(asked, Read.THE_ANSWER, rule)

        return self._answer(asked, read)

    def protection(self, branch: str) -> GitHubAnswer[Protection]:
        """`branch`'s rule, the status checks it requires, and whether it requires a review, read
        from its protection whole and from the rulesets on it. An unprotected branch has no rule
        and requires no check. Never not there: a protected branch whose protection or rulesets
        can't be read is couldn't check."""
        a_branch(branch)
        asked = f"the protection of {branch}"

        def read() -> GitHubAnswer[Protection]:
            protection = self._protection(branch)
            if protection is None:
                return GitHubAnswer(asked, Read.THE_ANSWER, Protection(NO_RULE, ()))
            added = self._ruleset(branch)
            return GitHubAnswer(asked, Read.THE_ANSWER, protection_of(protection, added))

        return self._answer(asked, read)

    def file_at(self, commit: str, path: str) -> GitHubAnswer[str]:
        """Whether the file `path` names, at the repository's root, is there at `commit`; the
        answer is its path. Its content isn't read.

        Not there: GitHub answers 404 for it, at a commit it shows exists. A reply for anything but
        that one file, a symbolic link among them, is couldn't check.
        """
        a_commit(commit)
        a_root_file(path)
        asked = f"{path} at {commit}"

        def read() -> GitHubAnswer[str]:
            body = self._root_file(commit, path)
            if body is None:
                return GitHubAnswer(asked, Read.NOT_THERE)
            replies.one_of(body, "type", FILE)
            if replies.text(body, "path") != path:
                raise CouldntCheck("GitHub answered for another file")
            return GitHubAnswer(asked, Read.THE_ANSWER, path)

        return self._answer(asked, read)

    def pull_requests(self, head: str, base: str) -> GitHubAnswer[tuple[Listed, ...]]:
        """Every pull request, in any state, from this repository's branch `head` into `base`, on
        GitHub's first page of them. An empty list is the answer, not not there: the round's
        branch has none yet."""
        a_branch(head)
        a_branch(base)
        asked = f"the pull requests from {head} into {base}"

        def read() -> GitHubAnswer[tuple[Listed, ...]]:
            query = (
                ("head", f"{self._repository.owner}:{head}"),
                ("base", base),
                ("state", "all"),
                ("per_page", str(PAGE_SIZE)),
            )
            sent = self._send(f"{self._repository.path}/pulls", query, self._permit)
            found = replies.list_from(sent)
            if len(found) >= PAGE_SIZE:
                raise CouldntCheck("GitHub lists a page of pull requests, and may leave some out")
            pulls = tuple(listed(item, head, base) for item in found)
            return GitHubAnswer(asked, Read.THE_ANSWER, pulls)

        return self._answer(asked, read)

    def tree(self, commit: str) -> GitHubAnswer[str]:
        """The sha of `commit`'s tree. Never not there."""
        a_commit(commit)
        asked = f"the tree of {commit}"

        def read() -> GitHubAnswer[str]:
            return GitHubAnswer(asked, Read.THE_ANSWER, self._tree_of(commit))

        return self._answer(asked, read)

    def workflow_runs(
        self, commit: str, *, page_limit: int
    ) -> GitHubAnswer[tuple[WorkflowRun, ...]]:
        """The workflow runs for `commit`. Not there: none, at a commit GitHub shows exists."""
        a_commit(commit)
        a_count(page_limit, "a page limit")

        asked = f"workflow runs at {commit}"

        def read() -> GitHubAnswer[tuple[WorkflowRun, ...]]:
            listed = self._pages(
                "actions/runs", (("head_sha", commit),), "workflow_runs", page_limit
            )
            runs = tuple(_workflow_run(run, commit) for run in listed)
            if len({run.id for run in runs}) != len(runs):
                raise CouldntCheck("GitHub's list of workflow runs changed while it was read")
            if not runs:
                self._prove_commit(commit)
                return GitHubAnswer(asked, Read.NOT_THERE)
            return GitHubAnswer(asked, Read.THE_ANSWER, runs)

        return self._answer(asked, read)

    def required_checks(self, branch: str) -> GitHubAnswer[tuple[RequiredCheck, ...]]:
        """The status checks `branch`'s protection requires, each with its app. Never not there.

        A branch with no protection, or none for status checks, is a 404, so couldn't check;
        never "no required checks". An empty list is given only when GitHub's 200 says so.
        """
        a_branch(branch)

        asked = f"required checks on {branch}"

        def read() -> GitHubAnswer[tuple[RequiredCheck, ...]]:
            path = f"branches/{quote(branch, safe='')}/protection/required_status_checks"
            checks = required_checks_of(self._get(path, ()))
            return GitHubAnswer(asked, Read.THE_ANSWER, checks)

        return self._answer(asked, read)

    def default_branch(self) -> GitHubAnswer[str]:
        """The name of the repository's default branch, as GitHub names it. Never not there."""

        def read() -> GitHubAnswer[str]:
            return GitHubAnswer(BRANCH_ASKED, Read.THE_ANSWER, self._default_branch())

        return self._answer(BRANCH_ASKED, read)

    def default_branch_head(self) -> GitHubAnswer[str]:
        """The commit the repository's default branch points at. Never not there."""

        def read() -> GitHubAnswer[str]:
            branch = self._default_branch()
            head = ref_commit(self._get(f"git/ref/heads/{branch}", ()), branch)
            return GitHubAnswer(HEAD_ASKED, Read.THE_ANSWER, head)

        return self._answer(HEAD_ASKED, read)

    def _default_branch(self) -> str:
        """The default branch's name, from the one GET of the repository itself."""
        permit = permit_for_the_repository(self._repository)
        branch = default_branch_text(self._send_get(self._repository.path, (), permit))
        if scrub(branch, [self._token]) != branch:
            raise CouldntCheck(HOLDS_THE_TOKEN)
        return a_default_branch(branch)

    def _answer[T](self, asked: str, read: Callable[[], GitHubAnswer[T]]) -> GitHubAnswer[T]:
        try:
            return read()
        except CouldntCheck as gap:
            # Not swallowed: a read that can't tell gives couldn't check, the third answer.
            reason = scrub(str(gap), [self._token])
            return GitHubAnswer(
                asked,
                Read.COULDNT_CHECK,
                reason=reason,
                status=gap.status,
                unusable=isinstance(gap, Unusable),
            )

    def _compared_files(self, base: str, candidate: str) -> list[object]:
        """The files listed on the first page of GitHub's comparison of `base...candidate`.

        `base` has to be `candidate` or an ancestor of it, so that the files are what `candidate`
        changed; anything else, a reply that isn't the first page, and a list as long as GitHub's
        limit are couldn't check.
        """
        body = self._get(f"compare/{base}...{candidate}", FIRST_PAGE)
        if not _ancestry(body, base, candidate):
            raise CouldntCheck("the candidate isn't built on its base")
        if len(replies.items(body, "commits")) > 1:
            raise CouldntCheck("GitHub's comparison didn't come back as its first page")
        files = replies.items(body, "files")
        if len(files) >= FILE_LIMIT:
            raise CouldntCheck(
                f"GitHub's comparison lists {len(files)} files, and may leave files out"
            )
        return files

    def _protection(self, branch: str) -> dict[str, object] | None:
        """`branch`'s protection, as GitHub gives it, or None for a branch GitHub says isn't
        protected."""
        path = f"branches/{quote(branch, safe='')}"
        if not is_protected(self._get(path, ())):
            return None
        return self._get(f"{path}/protection", ())

    def _lock_at(self, commit: str) -> dict[str, object]:
        """What the lock file at the repository's root locks at `commit`, by install path."""
        return self._lock_entries(self._get(f"{CONTENTS}/{LOCK_FILE}", (("ref", commit),)))

    def _lock_entries(self, contents: dict[str, object]) -> dict[str, object]:
        """What the lock file in GitHub's contents reply locks, by install path."""
        return _entries_in(file_text(contents, LOCK_FILE, "the lock file", self._blob))

    def _root_file(self, commit: str, path: str) -> dict[str, object] | None:
        """GitHub's contents reply for the file `path` names at the repository's root, or None when
        GitHub answers 404 for it at a commit it shows exists."""
        sent = self._send(
            f"{self._repository.path}/{CONTENTS}/{path}", (("ref", commit),), self._permit
        )
        if sent.status == replies.NOT_FOUND:
            self._prove_commit(commit)
            return None
        return replies.object_from(sent)

    def _blob(self, sha: str) -> dict[str, object]:
        """GitHub's reply for the git blob `sha`."""
        return self._get(f"git/blobs/{sha}", ())

    def _ruleset(self, branch: str) -> Ruleset:
        """What the rulesets active on `branch` add, from the first page of their rules."""
        path = f"{self._repository.path}/rules/branches/{quote(branch, safe='')}"
        sent = self._send(path, (("per_page", str(PAGE_SIZE)),), self._permit)
        rules = replies.list_from(sent)
        if len(rules) >= PAGE_SIZE:
            raise CouldntCheck("GitHub lists a page of rules, and may leave some out")
        return ruleset_of(rules)

    def _get(self, path: str, query: Sequence[tuple[str, str]]) -> dict[str, object]:
        """The JSON object at `path` under the repository, on the reader's permit."""
        return self._send_get(f"{self._repository.path}/{path}", query, self._permit)

    def _send_get(
        self, path: str, query: Sequence[tuple[str, str]], permit: Permit
    ) -> dict[str, object]:
        return replies.object_from(self._send(path, query, permit))

    def _send(self, path: str, query: Sequence[tuple[str, str]], permit: Permit) -> Reply:
        """GitHub's reply to one GET, of any status."""
        try:
            reply = self._outbound.send(
                "GET",
                API_HOST,
                path,
                query=query,
                headers=HEADERS,
                permit=permit,
                credential=self._token,
                body=None,
                timeout=self._timeout,
            )
        except NoAnswer as failure:
            # Not swallowed: no answer is couldn't check, with the guard's reason.
            raise CouldntCheck(str(failure)) from None
        return reply

    def _pages(
        self, path: str, query: Sequence[tuple[str, str]], key: str, page_limit: int
    ) -> list[object]:
        """Every item of a list GitHub pages, read to its end, or couldn't check.

        Each page is asked for by number, through the permit; GitHub's Link header is never
        followed. The list has to come to GitHub's `total_count`, the same on every page.
        """
        found: list[object] = []
        total = None
        for page in range(1, page_limit + 1):
            paged = (*query, ("per_page", str(PAGE_SIZE)), ("page", str(page)))
            body = self._get(path, paged)
            this_total = replies.whole_number(body, "total_count")
            if total is not None and this_total != total:
                raise CouldntCheck(f"GitHub's {key} changed while it was read")
            total = this_total
            batch = replies.items(body, key)
            found += batch
            if len(found) >= total or len(batch) < PAGE_SIZE:
                break
        else:
            raise CouldntCheck(f"GitHub's {key} runs past the page limit of {page_limit}")
        if len(found) != total:
            raise CouldntCheck(f"GitHub's {key} doesn't come to its total_count")
        return found

    def _tree_of(self, commit: str) -> str:
        """The sha of `commit`'s tree, from GitHub's reply for that commit."""
        body = self._get(f"commits/{commit}", ())
        if replies.commit(body, "sha") != commit:
            raise CouldntCheck("GitHub answered for another commit")
        return replies.commit(replies.field(replies.field(body, "commit"), "tree"), "sha")

    def _prove_commit(self, commit: str) -> None:
        """Raises unless GitHub shows `commit` exists, so that an empty list proves absence."""
        if replies.commit(self._get(f"commits/{commit}", ()), "sha") != commit:
            raise CouldntCheck("GitHub answered for another commit")


def a_root_file(path: object) -> str:
    """`path`, if it names a file at a repository's root and doesn't begin with a dot. Anything else
    is refused with `ValueError`, which doesn't repeat it."""
    if not isinstance(path, str) or ROOT_FILE.fullmatch(path) is None:
        raise ValueError("a root file's name is letters, digits, and . _ -, not first a dot")
    return path


def _paths_asked(paths: Iterable[str]) -> frozenset[str]:
    """`paths`, if they're a collection of text. Anything else is refused with `ValueError`, which
    doesn't repeat a path."""
    if isinstance(paths, str) or not isinstance(paths, Iterable):
        raise ValueError("paths are a collection of paths, not one text")
    asked = tuple(paths)
    if not all(isinstance(path, str) and path for path in asked):
        raise ValueError("a path is text")
    return frozenset(asked)


def _modes(entries: list[object]) -> dict[str, str]:
    """Each path in a tree's entries, with its mode. Reasons name no path and no mode."""
    modes: dict[str, str] = {}
    for entry in entries:
        path = replies.text(entry, "path")
        mode = replies.one_of(entry, "mode", TREE_MODES)
        replies.text(entry, "type")
        if path in modes:
            raise CouldntCheck("GitHub's tree lists a path twice")
        modes[path] = mode
    return modes


def _names_asked(names: Iterable[str]) -> tuple[object, ...]:
    """`names`, if they're a collection, not one text. Each is judged by the caller."""
    if isinstance(names, str) or not isinstance(names, Iterable):
        raise ValueError("names are a collection of names, not one text")
    return tuple(names)


def _locked_in(entries: dict[str, object], name: str) -> str | None:
    """The version the lock file's entries lock at `name`'s install path, or None for no entry."""
    key = DIRECT + name
    if key not in entries:
        return None
    entry = entries[key]
    if not isinstance(entry, dict):
        raise Unusable("the lock file's entry for the dependency isn't an object")
    if entry.get("name", name) != name:
        # npm writes an alias's real name here: its version is the other dependency's.
        raise Unusable("the lock file's entry for the dependency names another, as an alias")
    version = entry.get("version")
    if not isinstance(version, str) or not version.strip():
        raise Unusable("the lock file's entry for the dependency has no version text")
    return version


def _versions_in(entries: dict[str, object], names: Iterable[str]) -> dict[str, str]:
    """The version the lock file's entries lock for each of `names`, each of which has one."""
    versions = {}
    for name in names:
        version = _locked_in(entries, name)
        if version is None:
            raise Unusable(NO_ENTRY)
        versions[name] = version
    return versions


def locked_versions_in(text: str, names: Iterable[str]) -> dict[str, str]:
    """What `GitHubReader.locked_versions` gives, from the lock file's own text: a clone of the
    repository holds it too. A lock file SDS can't use raises `Unusable`."""
    asked_names = sorted({a_dependency_name(name) for name in _names_asked(names)})
    return _versions_in(_entries_in(text), asked_names)


def _is_actions(suite: object) -> bool:
    """Whether a check suite is GitHub Actions' own."""
    app = replies.field(suite, "app")
    return app is not None and replies.text(app, "slug") == ACTIONS


def _is_starting(suite: object) -> bool:
    """Whether a check suite is GitHub Actions' own and isn't completed."""
    return _is_actions(suite) and replies.field(suite, "status") != COMPLETED


def _entries_in(text: str) -> dict[str, object]:
    """What the lock file whose text is `text` locks, by install path."""
    lock = object_from(text)
    if lock is None:
        raise Unusable("the lock file isn't one JSON object with each key named once")
    version = lock.get("lockfileVersion")
    if type(version) is not int or version not in LOCK_FILE_VERSIONS:
        raise Unusable("the lock file's version isn't 2 or 3")
    entries = lock.get(ENTRIES_KEY)
    if type(entries) is not dict:
        raise Unusable("the lock file's entries aren't an object")
    return entries


def _ancestry(comparison: dict[str, object], ancestor: str, descendant: str) -> bool:
    """Whether a comparison of `ancestor...descendant` says the first is an ancestor, or is it.

    Its merge base has to agree with its status, or it's couldn't check.
    """
    status = replies.one_of(comparison, "status", frozenset(ANCESTRY))
    merge_base = replies.commit(replies.field(comparison, "merge_base_commit"), "sha")
    expected = {"ahead": ancestor, "identical": ancestor, "behind": descendant}
    if status in expected and merge_base != expected[status]:
        raise CouldntCheck(f"GitHub's comparison says {status} with another merge base")
    if status == "diverged" and merge_base in {ancestor, descendant}:
        raise CouldntCheck("GitHub's comparison says diverged at one of the two commits")
    return ANCESTRY[status]


def _named(listed: object) -> tuple[str, str, str | None]:
    """One file in a comparison's status, path, and a rename's old path (else None)."""
    path = replies.text(listed, "filename")
    status = replies.one_of(listed, "status", FILE_STATUSES)
    previous = replies.text(listed, "previous_filename") if status == "renamed" else None
    return status, path, previous


def _paths(listed: object) -> tuple[str, ...]:
    """The paths one file in a comparison gives: a rename's old and new path, else its own."""
    _, path, previous = _named(listed)
    return (path,) if previous is None else (path, previous)


def _file_change(listed: object) -> FileChange:
    """One file in a comparison, with its patch's lines. Reasons name no path and no line."""
    status, path, previous = _named(listed)
    if not isinstance(listed, dict) or "patch" not in listed:
        raise CouldntCheck("GitHub's comparison leaves out a file's changes")
    lines = replies.text(listed, "patch").split("\n")
    if not lines[0].startswith(HUNK):
        raise CouldntCheck("GitHub's patch doesn't start with a hunk header")
    return FileChange(status, path, previous, tuple(_line(line) for line in lines))


def _line(line: str) -> str:
    """A patch's line whole, or `HUNK` for a hunk header, whose line numbers are dropped."""
    if line.startswith(HUNK):
        if HUNK_HEADER.match(line) is None:
            raise CouldntCheck("a hunk header in GitHub's patch isn't in its documented form")
        return HUNK
    if line[:1] not in LINE_STARTS:
        raise CouldntCheck("a line of GitHub's patch starts with a character it doesn't document")
    return line


def _by_path(change: FileChange) -> tuple[str, str]:
    return change.path, change.previous_path or ""


def _check_run(run: object, commit: str, name: str) -> CheckRun:
    replies.whole_number(run, "id")
    if replies.text(run, "name") != name:
        raise CouldntCheck("GitHub listed a check run of another name")
    if replies.commit(run, "head_sha") != commit:
        raise CouldntCheck("GitHub listed a check run at another commit")
    app = replies.field(run, "app")
    app_id = None if app is None else replies.whole_number(app, "id")
    return CheckRun(name, *replies.status_and_conclusion(run), apps=frozenset({app_id}))


def _workflow_run(run: object, commit: str) -> WorkflowRun:
    if replies.commit(run, "head_sha") != commit:
        raise CouldntCheck("GitHub listed a workflow run at another commit")
    number = replies.whole_number(run, "id")
    return WorkflowRun(number, replies.text(run, "name"), *replies.status_and_conclusion(run))
