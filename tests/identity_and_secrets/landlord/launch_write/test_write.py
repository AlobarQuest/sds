"""The landlord caller's ask to write files into a launch: written, running, path refused, gone,
refused, or couldn't check."""

import base64
from typing import Any

import pytest

from sds.identity_and_secrets.landlord_launch import ENDED_STATUS
from sds.identity_and_secrets.landlord_launch_run import RUNNING_STATUS
from sds.identity_and_secrets.landlord_launch_write import (
    PATH_REFUSED_STATUS,
    WRITE_PATH,
    WRITTEN_STATUS,
    Write,
    WriteAnswer,
)
from sds.identity_and_secrets.landlord_replies import REFUSED_KEY, REFUSED_STATUS, Refusal
from sds.identity_and_secrets.placed_file import CredentialAnswer
from sds.identity_and_secrets.store import Read
from sds.modules.github.branch_writer import Written
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, HOST, reply
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH, OTHER_LAUNCH
from tests.identity_and_secrets.landlord.launch_write.conftest import (
    EVERY_KIND,
    EXECUTABLE,
    REMOVED,
    STEP,
    WRITTEN,
    written_body,
)


def _sent_files(landlord) -> list[dict[str, object]]:
    return landlord.sent[-1].json["files"]


@pytest.mark.usefixtures("launched")
@pytest.mark.parametrize(
    "files",
    [(WRITTEN,), (EXECUTABLE,), (REMOVED,), EVERY_KIND],
    ids=["a regular file", "an executable file", "a removed path", "a mix"],
)
def test_written_gives_nothing_more(write, files):
    answer = write(files=files)
    assert answer == WriteAnswer(Write.WRITTEN)


@pytest.mark.usefixtures("launched")
def test_the_ask_is_one_post_with_the_credential_only_in_its_header(write, landlord):
    sent = len(landlord.sent)
    write()
    [asked] = landlord.sent[sent:]
    assert (asked.method, asked.host, asked.path) == ("POST", HOST, WRITE_PATH)
    assert asked.headers["Authorization"] == f"Bearer {CREDENTIAL}"
    assert set(asked.json) == {"launch", "step", "files"}
    assert (asked.json["launch"], asked.json["step"]) == (LAUNCH, STEP)


@pytest.mark.usefixtures("launched")
def test_each_file_is_sent_in_the_asks_order_its_content_as_padded_base64(write, landlord):
    odd = Written("odd.bin", b"\xfb\xff", "100644")
    write(files=(*EVERY_KIND, odd))
    assert _sent_files(landlord) == [
        {
            "path": WRITTEN.path,
            "mode": "100644",
            "content": base64.b64encode(WRITTEN.content).decode(),
        },
        {"path": REMOVED.path, "removed": True},
        {
            "path": EXECUTABLE.path,
            "mode": "100755",
            "content": base64.b64encode(EXECUTABLE.content).decode(),
        },
        {"path": "odd.bin", "mode": "100644", "content": "+/8="},
    ]


@pytest.mark.usefixtures("launched")
def test_an_empty_file_is_written(write, landlord):
    empty = Written("empty.txt", b"", "100644")
    assert write(files=(empty,)).answer is Write.WRITTEN
    assert _sent_files(landlord) == [{"path": "empty.txt", "mode": "100644", "content": ""}]


def test_running_is_exactly_the_launch_and_step_asked(write, landlord):
    landlord.answer(reply(RUNNING_STATUS, {"launch": LAUNCH, "step": STEP}))
    assert write() == WriteAnswer(Write.RUNNING)


@pytest.mark.usefixtures("launched")
def test_a_path_the_landlord_refuses_names_it_and_nothing_is_written(write, landlord):
    landlord.refused_paths = {REMOVED.path, EXECUTABLE.path}
    answer = write()
    assert answer == WriteAnswer(Write.PATH_REFUSED, path=REMOVED.path)
    assert landlord.writes == {}


def test_path_refused_is_the_contracts_409(write, landlord):
    body = {"launch": LAUNCH, "step": STEP, "path": EXECUTABLE.path}
    landlord.answer(reply(PATH_REFUSED_STATUS, body))
    assert write() == WriteAnswer(Write.PATH_REFUSED, path=EXECUTABLE.path)


def test_a_refused_path_not_in_the_ask_is_couldnt_check(write, landlord):
    landlord.answer(reply(PATH_REFUSED_STATUS, {"launch": LAUNCH, "step": STEP, "path": "other"}))
    answer = write()
    assert answer.answer is Write.COULDNT_CHECK
    assert answer.path is None


@pytest.mark.usefixtures("launched")
def test_a_launch_removed_is_gone(write, caller):
    caller.remove_launch(LAUNCH)
    assert write() == WriteAnswer(Write.GONE)


def test_gone_is_exactly_the_launch_asked(write, landlord):
    landlord.answer(reply(ENDED_STATUS, {"launch": LAUNCH}))
    assert write().answer is Write.GONE


def test_a_launch_the_landlord_didnt_create_for_this_client_is_refused(write):
    answer = write(launch=OTHER_LAUNCH)
    assert answer == WriteAnswer(Write.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)


@pytest.mark.parametrize("launch", ["Launch-1", "launch_1", "", "-launch", 7, None, "a" * 64])
def test_a_launch_name_of_another_shape_is_refused_with_nothing_sent(write, landlord, launch):
    answer = write(launch=launch)
    assert answer == WriteAnswer(Write.REFUSED, refusal=Refusal.NOT_A_NAME)
    assert landlord.sent == []


@pytest.mark.parametrize(
    ("credential", "reason"),
    [
        (CredentialAnswer(Read.NOT_THERE), "the landlord credential isn't there"),
        (
            CredentialAnswer(Read.COULDNT_CHECK, reason="the source is down"),
            "the landlord credential couldn't be read",
        ),
        ("not an answer", "the landlord credential's source gave what isn't an answer"),
    ],
)
def test_a_credential_that_cant_be_read_is_couldnt_check_with_nothing_sent(
    write, landlord, placed, credential, reason
):
    placed.answer = credential
    answer = write()
    assert answer == WriteAnswer(Write.COULDNT_CHECK, reason=reason)
    assert landlord.sent == []


def test_a_source_that_raises_names_only_the_errors_type(write, placed):
    placed.raises = OSError(f"the vault said {CREDENTIAL}")
    answer = write()
    assert answer.answer is Write.COULDNT_CHECK
    assert answer.reason == "the landlord credential couldn't be read: OSError"


def test_no_answer_is_couldnt_check(write, landlord):
    landlord.raises = TimeoutError("timed out")
    answer = write()
    assert answer.answer is Write.COULDNT_CHECK
    assert answer.reason.startswith("the landlord gave no answer")


@pytest.mark.usefixtures("guard_refuses")
def test_the_guards_refusal_is_couldnt_check_with_nothing_sent(write, landlord):
    answer = write()
    assert answer.answer is Write.COULDNT_CHECK
    assert answer.reason.startswith("the guard refused the ask")
    assert landlord.sent == []


@pytest.mark.parametrize("status", [201, 204, 400, 401, 404, 422, 500, 503])
def test_a_status_the_contract_doesnt_name_is_couldnt_check(write, landlord, status):
    landlord.answer(reply(status, written_body()))
    answer = write()
    assert answer.answer is Write.COULDNT_CHECK
    assert answer.reason == f"the landlord answered {status}, which its contract doesn't name"


def test_the_contracts_statuses(write, landlord):
    assert (WRITTEN_STATUS, PATH_REFUSED_STATUS) == (200, 409)
    landlord.answer(reply(WRITTEN_STATUS, written_body()))
    assert write().answer is Write.WRITTEN


def test_a_403_that_isnt_the_one_refusal_is_couldnt_check(write, landlord):
    landlord.answer(reply(REFUSED_STATUS, {REFUSED_KEY: "something_else"}))
    assert write().answer is Write.COULDNT_CHECK


@pytest.mark.usefixtures("launched")
def test_an_answer_is_never_read_as_true_or_false(write):
    answer = write()
    with pytest.raises(TypeError):
        bool(answer)
    with pytest.raises(TypeError):
        bool(answer.answer)


def _wrong(**fields: Any) -> dict[str, Any]:
    """Fields of the wrong kind, for an answer that refuses them."""
    return fields


@pytest.mark.parametrize(
    "made",
    [
        lambda: WriteAnswer(Write.WRITTEN, path="a.txt"),
        lambda: WriteAnswer(Write.WRITTEN, reason="why"),
        lambda: WriteAnswer(Write.RUNNING, path="a.txt"),
        lambda: WriteAnswer(Write.PATH_REFUSED),
        lambda: WriteAnswer(Write.PATH_REFUSED, path="/a"),
        lambda: WriteAnswer(Write.PATH_REFUSED, **_wrong(path=7)),
        lambda: WriteAnswer(Write.PATH_REFUSED, path="a", refusal=Refusal.NOT_ON_THE_LIST),
        lambda: WriteAnswer(Write.GONE, refusal=Refusal.NOT_ON_THE_LIST),
        lambda: WriteAnswer(Write.REFUSED),
        lambda: WriteAnswer(Write.COULDNT_CHECK),
        lambda: WriteAnswer(Write.COULDNT_CHECK, reason="  "),
        lambda: WriteAnswer(Write.COULDNT_CHECK, path="a", reason="why"),
        lambda: WriteAnswer(**_wrong(answer="written")),
    ],
)
def test_an_answer_gives_only_what_its_kind_gives(made):
    with pytest.raises(ValueError):
        made()
