"""The dev run's read-only check, `deploy/dev/verify.py`: each service's running commit and health,
read through the outbound guard over a fake sender, so no test reaches a network."""

import importlib.util
import json

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.instance.build_commit import COMMIT_FIELD
from tests.landlord.dev_kit.conftest import KIT

COMMIT = "a" * 40
OTHER = "b" * 40


def _verify():
    spec = importlib.util.spec_from_file_location("dev_kit_verify", KIT / "verify.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verify = _verify()


def services_file(tmp_path, *services):
    text = ""
    for name, expected in services:
        text += (
            f'[services.{name}]\nhost = "{name}.dev.example.test"\n'
            'commit_path = "/version"\nhealth_path = "/health"\n'
        )
        if expected:
            text += f'commit = "{expected}"\n'
    path = tmp_path / "services.toml"
    path.write_text(text)
    return path


def sender(replies):
    """Answers each URL from `replies`: a `Reply`, or an exception to raise."""
    sent = []

    def send(method, url, headers, body, timeout, largest_body=None):
        sent.append((method, url, dict(headers), body))
        reply = replies[url]
        if isinstance(reply, Exception):
            raise reply
        return reply

    send.sent = sent
    return send


def commit_reply(commit):
    return Reply(200, json.dumps({COMMIT_FIELD: commit}).encode())


def run(tmp_path, capsys, replies, *services):
    send = sender(replies)
    code = verify.main(
        [str(services_file(tmp_path, *services))], Outbound(send, sleep=lambda _: None)
    )
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    return code, lines, send.sent


def replies_for(name, commit_answer, health_answer):
    return {
        f"https://{name}.dev.example.test/version": commit_answer,
        f"https://{name}.dev.example.test/health": health_answer,
    }


def test_a_service_running_the_commit_it_should_and_healthy_is_passed(tmp_path, capsys):
    replies = replies_for("landlord", commit_reply(COMMIT), Reply(200, b""))
    code, lines, sent = run(tmp_path, capsys, replies, ("landlord", COMMIT))
    assert code == 0
    assert lines[0] == {"service": "landlord", "answer": "passed", "commit": COMMIT, "reason": ""}
    assert lines[-1] == {"answer": "passed", "reason": ""}
    assert all(method == "GET" and body is None for method, _, _, body in sent)
    assert not any("Authorization" in headers for _, _, headers, _ in sent)


def test_a_service_with_no_commit_to_match_passes_on_any_it_reports(tmp_path, capsys):
    replies = replies_for("member", commit_reply(OTHER), Reply(200, b""))
    code, lines, _ = run(tmp_path, capsys, replies, ("member", None))
    assert code == 0
    assert lines[0]["commit"] == OTHER


def test_a_service_running_another_commit_is_failed(tmp_path, capsys):
    replies = replies_for("landlord", commit_reply(OTHER), Reply(200, b""))
    code, lines, _ = run(tmp_path, capsys, replies, ("landlord", COMMIT))
    assert code == 1
    assert lines[0]["answer"] == "failed"
    assert lines[-1] == {"answer": "failed", "reason": "landlord"}


def test_a_service_failing_its_health_check_is_failed(tmp_path, capsys):
    replies = replies_for("landlord", commit_reply(COMMIT), Reply(500, b""))
    code, lines, _ = run(tmp_path, capsys, replies, ("landlord", COMMIT))
    assert code == 1
    assert "500" in lines[0]["reason"]


@pytest.mark.parametrize(
    "commit_answer",
    [Reply(200, b"not json"), Reply(404, b""), OSError("no route")],
)
def test_a_commit_that_cant_be_read_is_couldnt_check(tmp_path, capsys, commit_answer):
    replies = replies_for("landlord", commit_answer, Reply(200, b""))
    code, lines, _ = run(tmp_path, capsys, replies, ("landlord", COMMIT))
    assert code == 3
    assert lines[0]["answer"] == "couldn't check"
    assert lines[0]["commit"] is None


def test_a_health_check_with_no_answer_is_couldnt_check(tmp_path, capsys):
    replies = replies_for("landlord", commit_reply(COMMIT), OSError("no route"))
    code, lines, _ = run(tmp_path, capsys, replies, ("landlord", COMMIT))
    assert code == 3
    assert lines[0]["answer"] == "couldn't check"


def test_failed_outranks_couldnt_check_across_services(tmp_path, capsys):
    replies = replies_for("landlord", OSError("no route"), Reply(200, b""))
    replies |= replies_for("member", commit_reply(COMMIT), Reply(503, b""))
    code, lines, _ = run(tmp_path, capsys, replies, ("landlord", None), ("member", None))
    assert code == 1
    assert lines[-1] == {"answer": "failed", "reason": "member"}


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[services.x]\n",
        '[services.x]\nhost = "x.example.test"\ncommit_path = "/v"\n',
        '[services.x]\nhost = "x.example.test"\ncommit_path = "/v"\nhealth_path = "/h"\nport = 1\n',
        '[services.x]\nhost = "x.example.test"\ncommit_path = "/v"\nhealth_path = "/h"\n'
        'commit = "abc"\n',
        "[services\n",
        'other = "x"\n',
    ],
)
def test_a_services_file_it_cant_read_whole_is_couldnt_check(tmp_path, capsys, text):
    path = tmp_path / "services.toml"
    path.write_text(text)
    code = verify.main([str(path)], Outbound(sender({}), sleep=lambda _: None))
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert code == 3
    assert lines[-1]["answer"] == "couldn't check"


def test_a_missing_services_file_is_couldnt_check(tmp_path, capsys):
    code = verify.main([str(tmp_path / "none.toml")], Outbound(sender({}), sleep=lambda _: None))
    assert code == 3
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["answer"] == "couldn't check"
