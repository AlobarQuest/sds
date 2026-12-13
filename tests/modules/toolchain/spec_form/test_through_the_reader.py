"""The spec form read through the real GitHub reader, over the fake GitHub: a 404 for the manifest
at a commit GitHub shows is no manifest, and a 404 it can't prove is couldn't check."""

from sds.identity_and_secrets.outbound import Reply
from sds.modules.toolchain.npm import SpecForm
from sds.modules.toolchain.spec_form_read import SpecFormAnswer, SpecFormRead, spec_form_at
from tests.modules.github.conftest import (
    Made,
    github,
    outbound,
    reader,
    repository,
    token,
    waits,
)
from tests.modules.toolchain.conftest import NAME, with_spec

__all__ = ["github", "outbound", "reader", "repository", "token", "waits"]

NOT_FOUND = Reply(404, b'{"message": "Not Found"}')


def test_a_manifest_github_sends_gives_its_form(reader, github):
    Made.on_manifest(github, Made.COMMIT, Made.manifest_contents(with_spec("~2.0.0")))
    answer = spec_form_at(NAME, Made.COMMIT, reader)
    assert answer == SpecFormAnswer(SpecFormRead.FORM, form=SpecForm.TILDE)


def test_a_404_at_a_commit_github_shows_is_no_manifest(reader, github):
    Made.on_manifest(github, Made.COMMIT, NOT_FOUND)
    Made.on_commit(github, Made.COMMIT)
    assert spec_form_at(NAME, Made.COMMIT, reader) == SpecFormAnswer(SpecFormRead.NO_MANIFEST)


def test_a_404_with_the_commit_404_too_is_couldnt_check(reader, github):
    Made.on_manifest(github, Made.COMMIT, NOT_FOUND)
    assert spec_form_at(NAME, Made.COMMIT, reader) == SpecFormAnswer(SpecFormRead.COULDNT_CHECK)


def test_a_404_with_the_commit_unreadable_is_couldnt_check(reader, github):
    Made.on_manifest(github, Made.COMMIT, NOT_FOUND)
    github.on(f"{Made.REPO}/commits/{Made.COMMIT}", Reply(500, b"{}"))
    assert spec_form_at(NAME, Made.COMMIT, reader) == SpecFormAnswer(SpecFormRead.COULDNT_CHECK)
