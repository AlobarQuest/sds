"""Rule 23, the GitHub reader's part: the token goes only into the Authorization header.

It never shows in a URL, another header, an error, a `repr`, or an answer's reason, and a redirect
never takes it anywhere else.
"""

import io
import urllib.request
import urllib.response
from email.message import Message

import pytest

from sds.identity_and_secrets.https_sender import HttpsSender, no_redirect_opener
from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.modules.github import files_changed_call, locked_version_call, member_checks_call
from sds.modules.github.answers import Read, with_status
from sds.modules.github.reader import GitHubReader


def every_read(reader, made):
    return [
        reader.check_run(made.COMMIT, "tests", page_limit=2),
        reader.is_ancestor(made.COMMIT, made.OTHER_COMMIT),
        reader.files_changed(made.COMMIT, made.OTHER_COMMIT),
        reader.lines_changed(made.COMMIT, made.OTHER_COMMIT),
        reader.file_modes(made.COMMIT, ["app.py"]),
        reader.pull_request(7),
        reader.workflow_runs(made.COMMIT, page_limit=2),
        reader.required_checks("main"),
        reader.locked_version(made.COMMIT, "left-pad"),
        reader.default_branch_head(),
    ]


def test_rule_23_the_token_goes_only_in_the_authorization_header(reader, github, made):
    made.on_check_runs(github, made.COMMIT, made.check_runs(made.run()))
    github.on(f"{made.REPO}/pulls/7", made.pull_request())
    every_read(reader, made)
    assert github.sent
    for sent in github.sent:
        assert made.TOKEN not in sent.url
        assert sent.headers["Authorization"] == f"Bearer {made.TOKEN}"
        others = [value for name, value in sent.headers.items() if name != "Authorization"]
        assert not any(made.TOKEN in value for value in others)


def test_rule_23_the_token_never_shows_in_the_readers_repr(reader, made):
    assert made.TOKEN not in repr(reader)
    assert made.TOKEN not in str(reader)


def test_rule_23_an_echoed_token_never_reaches_an_answer(reader, github, made):
    echoed = f'{{"message": "bad credentials: {made.TOKEN}"}}'.encode()
    github.on(f"{made.REPO}/pulls/7", Reply(401, echoed))
    github.on(f"{made.REPO}/branches/main/protection/required_status_checks", Reply(200, echoed))
    github.on(made.REPO, Reply(200, echoed))
    for answer in every_read(reader, made):
        assert answer.answer is Read.COULDNT_CHECK
        assert made.TOKEN not in answer.reason
        assert made.TOKEN not in repr(answer)


def test_rule_23_a_sender_error_that_holds_the_token_gives_only_its_type(reader, github, made):
    github.raises = OSError(f"connection reset while sending Bearer {made.TOKEN}")
    for answer in every_read(reader, made):
        assert answer.answer is Read.COULDNT_CHECK
        assert made.TOKEN not in answer.reason
        assert "OSError" in answer.reason


class FakeHttps(urllib.request.BaseHandler):
    """Stands for the network inside the real opener: every https request ends here."""

    handler_order = 400

    def __init__(self, status, location):
        self.status = status
        self.location = location
        self.sent = []

    def https_open(self, request):
        self.sent.append(request)
        headers = Message()
        headers["Location"] = self.location
        reply = urllib.response.addinfourl(
            io.BytesIO(b"{}"), headers, request.full_url, self.status
        )
        setattr(reply, "msg", "Moved")
        return reply


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_rule_23_a_redirect_is_refused_and_nothing_is_sent_again(
    repository, token, waits, made, status
):
    opener = no_redirect_opener()
    network = FakeHttps(status, "https://elsewhere.example/collect")
    opener.add_handler(network)
    reader = GitHubReader(
        repository, token, Outbound(HttpsSender(opener), sleep=waits.append), timeout=made.TIMEOUT
    )
    answer = reader.pull_request(7)
    assert answer.answer is Read.COULDNT_CHECK
    assert "redirect" in answer.reason
    assert len(network.sent) == 1
    assert network.sent[0].full_url.startswith("https://api.github.com/")


def test_rule_23_an_echoed_token_in_the_lock_file_never_reaches_an_answer(reader, github, made):
    lock = made.lock({"node_modules/left-pad": {"version": " ", "note": made.TOKEN}})
    made.on_lock(github, made.COMMIT, made.contents(lock))
    answer = reader.locked_version(made.COMMIT, "left-pad")
    assert answer.answer is Read.COULDNT_CHECK
    assert made.TOKEN not in answer.reason


def test_rule_23_a_locked_version_reply_holds_no_reason_so_no_token(reader, github, made):
    made.on_lock(github, made.COMMIT, Reply(401, f"bad credentials: {made.TOKEN}".encode()))
    read = reader.locked_version(made.COMMIT, "left-pad")
    assert read.answer is Read.COULDNT_CHECK
    text = locked_version_call.reply("left-pad", made.COMMIT, made.OTHER_COMMIT, read, read)
    assert made.TOKEN not in text
    assert read.reason not in text


def test_rule_23_a_reason_from_a_refusal_that_echoes_the_token_holds_only_githubs_status(
    reader, github, made
):
    echoed = f'{{"message": "bad credentials: {made.TOKEN}"}}'.encode()
    github.on(made.REPO, Reply(401, echoed))
    comparison = f"{made.REPO}/compare/{made.COMMIT}...{made.OTHER_COMMIT}"
    github.on(comparison, Reply(401, echoed), page=1, per_page=1)
    checks = member_checks_call.read(reader, made.COMMIT)
    checks_text = member_checks_call.reply(made.COMMIT, checks)
    checks_read = member_checks_call.read_reply(checks_text, made.COMMIT)
    files = reader.files_changed(made.COMMIT, made.OTHER_COMMIT)
    files_text = files_changed_call.reply(made.COMMIT, made.OTHER_COMMIT, files)
    files_read = files_changed_call.read_reply(files_text, made.COMMIT, made.OTHER_COMMIT)
    shown = [with_status(read.reason, read.status) for read in (checks_read, files_read)]
    assert all(said.endswith("GitHub answered 401") for said in shown)
    for said in (checks.reason, checks_text, files.reason, files_text, *shown):
        assert made.TOKEN not in said
        assert "bad credentials" not in said
