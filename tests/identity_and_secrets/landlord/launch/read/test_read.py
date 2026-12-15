"""The landlord caller's ask to read a launch's changed files out: read, running, gone, refused, or
couldn't check."""

from typing import Any

import pytest

from sds.identity_and_secrets.landlord_launch import ENDED_STATUS
from sds.identity_and_secrets.landlord_launch_read import (
    READ_PATH,
    READ_STATUS,
    ReadAnswer,
    ReadOut,
    Unwritable,
)
from sds.identity_and_secrets.landlord_launch_run import RUNNING_STATUS
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    Refusal,
)
from sds.identity_and_secrets.placed_file import CredentialAnswer
from sds.identity_and_secrets.store import Read
from sds.modules.github.branch_writer import Removed, Written
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, HOST, reply
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH, OTHER_LAUNCH
from tests.identity_and_secrets.landlord.launch.read.conftest import (
    EVERY_KIND,
    EXECUTABLE,
    REMOVED,
    SYMLINK,
    WRITTEN,
    gone,
    held,
    read_body,
)


@pytest.mark.usefixtures("started")
def test_read_gives_each_kind_of_change_as_the_writer_takes_it(read, landlord):
    landlord.files = EVERY_KIND
    answer = read()
    assert answer.answer is ReadOut.READ
    assert answer.files == (
        Written(*EXECUTABLE),
        Removed(REMOVED),
        Written(*WRITTEN),
    )
    assert answer.unwritable == (Unwritable(SYMLINK[0], "a symlink"),)
    assert (answer.refusal, answer.reason) == (None, "")


@pytest.mark.usefixtures("started")
def test_a_symlinks_target_isnt_kept(read, landlord):
    landlord.files = [held(*SYMLINK, mode="120000")]
    answer = read()
    assert answer.answer is ReadOut.READ
    assert answer.files == ()
    assert [vars(each) for each in answer.unwritable] == [
        {"path": "docs/latest", "kind": "a symlink"}
    ]
    assert SYMLINK[1] not in repr(answer).encode()


@pytest.mark.usefixtures("started")
def test_nothing_changed_reads_no_files(read):
    answer = read()
    assert answer.answer is ReadOut.READ
    assert (answer.files, answer.unwritable) == ((), ())


@pytest.mark.usefixtures("started")
def test_read_is_sorted_by_path_whatever_order_the_landlord_gives(read, landlord):
    landlord.files = list(reversed(EVERY_KIND))
    first = read()
    landlord.files = EVERY_KIND
    assert read() == first
    assert [change.path for change in first.files] == sorted(change.path for change in first.files)


@pytest.mark.usefixtures("started")
def test_an_empty_file_is_read(read, landlord):
    landlord.files = [held("empty.txt", b"")]
    assert read().files == (Written("empty.txt", b"", "100644"),)


def test_the_ask_is_one_post_naming_only_the_launch_with_the_credential_in_its_header(
    read, landlord
):
    read()
    sent = landlord.sent[-1]
    assert (sent.method, sent.host, sent.path) == ("POST", HOST, READ_PATH)
    assert sent.json == {"launch": LAUNCH}
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"


def test_running_is_exactly_the_launch_asked(read, landlord):
    landlord.answer(reply(RUNNING_STATUS, {"launch": LAUNCH}))
    answer = read()
    assert answer.answer is ReadOut.RUNNING
    assert (answer.files, answer.unwritable, answer.refusal, answer.reason) == (
        None,
        None,
        None,
        "",
    )


@pytest.mark.usefixtures("started")
def test_a_launch_removed_is_gone(read, caller):
    caller.remove_launch(LAUNCH)
    assert read().answer is ReadOut.GONE


def test_gone_is_exactly_the_launch_asked(read, landlord):
    landlord.answer(reply(ENDED_STATUS, {"launch": LAUNCH}))
    assert read().answer is ReadOut.GONE


def test_a_launch_the_landlord_didnt_create_for_this_client_is_refused(read, landlord):
    answer = read(OTHER_LAUNCH)
    assert answer.answer is ReadOut.REFUSED
    assert answer.refusal is Refusal.NOT_ON_THE_LIST
    assert (answer.files, answer.unwritable, answer.reason) == (None, None, "")


@pytest.mark.parametrize("launch", ["Launch-1", "launch_1", "", "-launch", 7, None, "a" * 64])
def test_a_launch_name_of_another_shape_is_refused_with_nothing_sent(read, landlord, launch):
    sent = len(landlord.sent)
    answer = read(launch)
    assert answer.answer is ReadOut.REFUSED
    assert answer.refusal is Refusal.NOT_A_NAME
    assert len(landlord.sent) == sent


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
    read, landlord, placed, credential, reason
):
    sent = len(landlord.sent)
    placed.answer = credential
    answer = read()
    assert answer.answer is ReadOut.COULDNT_CHECK
    assert answer.reason == reason
    assert len(landlord.sent) == sent


def test_a_source_that_raises_names_only_the_errors_type(read, placed):
    placed.raises = OSError(f"the vault said {CREDENTIAL}")
    answer = read()
    assert answer.answer is ReadOut.COULDNT_CHECK
    assert answer.reason == "the landlord credential couldn't be read: OSError"


def test_no_answer_is_couldnt_check(read, landlord):
    landlord.raises = TimeoutError("timed out")
    answer = read()
    assert answer.answer is ReadOut.COULDNT_CHECK
    assert answer.reason.startswith("the landlord gave no answer")


@pytest.mark.usefixtures("guard_refuses")
def test_the_guards_refusal_is_couldnt_check_with_nothing_sent(read, landlord):
    sent = len(landlord.sent)
    answer = read()
    assert answer.answer is ReadOut.COULDNT_CHECK
    assert answer.reason.startswith("the guard refused the ask")
    assert len(landlord.sent) == sent


@pytest.mark.parametrize("status", [201, 204, 400, 401, 404, 409, 500, 503])
def test_a_status_the_contract_doesnt_name_is_couldnt_check(read, landlord, status):
    landlord.answer(reply(status, read_body()))
    answer = read()
    assert answer.answer is ReadOut.COULDNT_CHECK
    assert answer.reason == f"the landlord answered {status}, which its contract doesn't name"


def test_a_403_that_isnt_the_one_refusal_is_couldnt_check(read, landlord):
    landlord.answer(reply(REFUSED_STATUS, {REFUSED_KEY: "something_else"}))
    assert read().answer is ReadOut.COULDNT_CHECK


def test_read_status_is_the_contracts(read, landlord):
    landlord.answer(reply(READ_STATUS, read_body([gone(REMOVED)])))
    assert read().files == (Removed(REMOVED),)


@pytest.mark.usefixtures("started")
def test_an_answer_is_never_read_as_true_or_false(read):
    answer = read()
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
        lambda: ReadAnswer(ReadOut.READ),
        lambda: ReadAnswer(ReadOut.READ, files=(), unwritable=(), reason="why"),
        lambda: ReadAnswer(ReadOut.READ, **_wrong(files=[], unwritable=())),
        lambda: ReadAnswer(ReadOut.READ, **_wrong(files=("a.txt",), unwritable=())),
        lambda: ReadAnswer(ReadOut.READ, files=(Removed("b"), Removed("a")), unwritable=()),
        lambda: ReadAnswer(
            ReadOut.READ, files=(Removed("a"),), unwritable=(Unwritable("a", "a symlink"),)
        ),
        lambda: ReadAnswer(ReadOut.READ, files=(Removed("a"), Removed("a")), unwritable=()),
        lambda: ReadAnswer(ReadOut.READ, **_wrong(files=(), unwritable=(("a", "a symlink"),))),
        lambda: ReadAnswer(ReadOut.RUNNING, files=(), unwritable=()),
        lambda: ReadAnswer(ReadOut.GONE, refusal=Refusal.NOT_ON_THE_LIST),
        lambda: ReadAnswer(ReadOut.REFUSED),
        lambda: ReadAnswer(ReadOut.COULDNT_CHECK),
        lambda: ReadAnswer(ReadOut.COULDNT_CHECK, reason="  "),
        lambda: ReadAnswer(**_wrong(answer="read")),
    ],
)
def test_an_answer_gives_only_what_its_kind_gives(made):
    with pytest.raises(ValueError):
        made()


@pytest.mark.parametrize(
    "made",
    [
        lambda: Unwritable("a", "a submodule"),
        lambda: Unwritable("a", "a regular file"),
        lambda: Unwritable("/a", "a symlink"),
        lambda: Unwritable(".git/config", "a symlink"),
    ],
)
def test_an_unwritable_path_is_a_symlinks(made):
    with pytest.raises(ValueError):
        made()
