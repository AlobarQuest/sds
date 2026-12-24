"""What the npm members' lock files install, read at each member's default branch through the GitHub
module's reader, on a token asked of the secret store at each read. GitHub here is made up."""

import json

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.members_and_directives.feature_in_force import FeatureIs
from sds.members_and_directives.npm_on_the_record import DependenciesUnreadError, NpmOnTheRecord
from sds.members_and_directives.on_the_record import MemberUnreadError
from sds.modules.github.installed import Installed, LockedDependency
from sds.modules.toolchain.npm import MembersDependencies, Refusal
from tests.members_and_directives.on_the_record.conftest import MEMBER
from tests.modules.github.conftest import FakeGitHub, Made
from tests.modules.github.station.conftest import NO_TOKEN, NOW, StandInTokens

MANIFEST = {"dependencies": {"left-pad": "^1.3.0"}, "devDependencies": {"@types/node": "20.1.0"}}
LOCKED = {
    "node_modules/left-pad": {"version": "1.3.0"},
    "node_modules/@types/node": {"version": "20.1.0"},
    "node_modules/left-pad/node_modules/other": {"version": "0.1.0"},
}

INSTALLED = Installed(
    direct={"left-pad": "1.3.0", "@types/node": "20.1.0"},
    locked=frozenset(
        {
            LockedDependency("left-pad", "1.3.0"),
            LockedDependency("@types/node", "20.1.0"),
            LockedDependency("other", "0.1.0"),
        }
    ),
)


@pytest.fixture
def github():
    return FakeGitHub()


@pytest.fixture
def tokens():
    return StandInTokens()


@pytest.fixture
def npm(reads, tokens, github):
    outbound = Outbound(github, sleep=lambda seconds: None)
    return NpmOnTheRecord(reads, tokens, outbound, lambda: NOW, timeout=Made.TIMEOUT)


def on_the_default_branch(github, manifest=MANIFEST, locked=LOCKED):
    github.on(Made.REPO, Made.repository("main"))
    github.on(f"{Made.REPO}/git/ref/heads/main", Made.ref(Made.COMMIT))
    Made.on_manifest(github, Made.COMMIT, Made.manifest_contents(json.dumps(manifest)))
    Made.on_lock(github, Made.COMMIT, Made.contents(Made.lock(locked)))


def test_each_direct_dependency_has_its_locked_version(npm, onboard, github, tokens):
    onboard()
    on_the_default_branch(github)
    assert npm.installed(MEMBER) == MembersDependencies(INSTALLED, {})
    assert tokens.asked == [("repository-resource-1", "example-owner/example-app", NOW)]


def test_a_dependency_make_cant_update_says_why(npm, onboard, github):
    onboard()
    manifest = {"dependencies": {"left-pad": ">=1.3.0", "@types/node": "20.1.0"}}
    on_the_default_branch(github, manifest=manifest)
    refused = {"left-pad": Refusal.NOT_A_KEPT_FORM}
    assert npm.installed(MEMBER) == MembersDependencies(INSTALLED, refused)


def test_a_linked_dependency_leaves_the_others_read(npm, onboard, github):
    onboard()
    link = {"node_modules/left-pad": {"resolved": "../left-pad", "link": True}}
    on_the_default_branch(github, locked=LOCKED | link)
    found = npm.installed(MEMBER).installed
    assert (found.direct, found.linked) == ({"@types/node": "20.1.0"}, {"left-pad"})


def test_whether_update_is_on_is_the_records(npm, onboard):
    onboard()
    off = onboard("app-b", features=())
    assert npm.update(MEMBER).answer is FeatureIs.ON
    assert npm.update(off).answer is FeatureIs.OFF


def test_the_npm_members_are_the_records(npm, onboard):
    onboard()
    onboard("app-b", npm=False)
    assert npm.npm_members() == (MEMBER,)


def test_a_manifest_with_no_dependencies_has_none(npm, onboard, github):
    onboard()
    on_the_default_branch(github, manifest={"name": "example-app"}, locked={})
    assert npm.installed(MEMBER).installed == Installed(direct={}, locked=frozenset())


def test_a_member_not_onboarded_raises_before_anything_is_sent(npm, github, tokens):
    with pytest.raises(MemberUnreadError):
        npm.installed(MEMBER)
    assert (github.sent, tokens.asked) == ([], [])


def test_no_token_raises_before_anything_is_sent(npm, onboard, github, tokens):
    onboard()
    tokens.answer = NO_TOKEN
    with pytest.raises(DependenciesUnreadError):
        npm.installed(MEMBER)
    assert github.sent == []


@pytest.mark.parametrize(
    "broken",
    [
        "head",
        "manifest missing",
        "manifest of another shape",
        "a dependency not locked",
        "a lock file of another shape",
        "a dependency's name that isn't npm's",
    ],
)
def test_what_arrives_unchecked_is_couldnt_check(npm, onboard, github, broken):
    onboard()
    on_the_default_branch(github)
    if broken == "head":
        github.on(f"{Made.REPO}/git/ref/heads/main", Reply(200, b'{"object": "made-up-text"}'))
    if broken == "manifest missing":
        Made.on_manifest(github, Made.COMMIT, Reply(404, b"{}"))
        Made.on_commit(github, Made.COMMIT)
    if broken == "manifest of another shape":
        manifest = Made.manifest_contents('{"dependencies": ["made-up-text"]}')
        Made.on_manifest(github, Made.COMMIT, manifest)
    if broken == "a dependency not locked":
        Made.on_lock(github, Made.COMMIT, Made.contents(Made.lock({})))
    if broken == "a lock file of another shape":
        Made.on_lock(github, Made.COMMIT, Made.contents(b"made-up-text"))
    if broken == "a dependency's name that isn't npm's":
        manifest = Made.manifest_contents('{"dependencies": {"made-up-text !": "1.0.0"}}')
        Made.on_manifest(github, Made.COMMIT, manifest)
    with pytest.raises(DependenciesUnreadError) as raised:
        npm.installed(MEMBER)
    assert "made-up-text" not in str(raised.value)
    assert Made.TOKEN not in str(raised.value)
