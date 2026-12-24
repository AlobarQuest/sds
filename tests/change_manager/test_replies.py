"""Every reply the instance gives is one of three answers (build quality 2): stored or the works,
refused naming the `Refusal` member, or couldn't check."""

import pytest

from sds.change_manager.caller import Choice
from sds.identity_and_secrets.outbound import NoAnswer
from sds.instance.web import wire
from sds.intake.answers import Refusal, Taken
from tests.change_manager.conftest import read_page, read_work

STORED = {wire.TAKEN: Taken.STORED.value}
COULDNT = {wire.TAKEN: Taken.COULDNT_CHECK.value}


def refused_body(name):
    return {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: name}


@pytest.fixture
def version(caller, instance, token, read_body):
    instance.replies(200, read_body)
    work = read_work(caller, token).given
    [version] = work.versions
    return version


@pytest.fixture
def answer(caller, instance, token, version):
    """Answer with `body` and `status` from the instance."""

    def answered(status, body):
        instance.replies(status, body)
        return caller.answer(token, version, Choice.APPROVE)

    return answered


@pytest.fixture
def read(caller, instance, token):
    def got(status, body):
        instance.replies(status, body)
        return read_page(caller, token)

    return got


def test_a_stored_answer_is_stored(answer):
    given = answer(200, STORED)
    assert given.taken is Taken.STORED


def test_the_read_gives_a_page_of_the_works(read, read_body):
    given = read(200, read_body)
    assert given.taken is Taken.STORED
    assert [work.work for work in given.given.works] == ["work-made-up-1"]


@pytest.mark.parametrize("refusal", list(Refusal))
def test_a_refusal_names_its_member(answer, read, refusal):
    for given in (answer(400, refused_body(refusal.name)), read(400, refused_body(refusal.name))):
        assert given.taken is Taken.REFUSED
        assert given.refusal is refusal


@pytest.mark.parametrize(
    "body",
    [
        refused_body("NOT_A_MEMBER_OF_REFUSAL"),
        refused_body(Refusal.NOT_AN_ANSWER.value),
        {wire.TAKEN: Taken.REFUSED.value},
        refused_body(["NOT_AN_ANSWER"]),
        refused_body(None),
        refused_body("NOT_AN_ANSWER") | {"detail": "more"},
        COULDNT,
        STORED,
        {"error": {"code": 400}},
        [],
    ],
)
def test_any_other_400_couldnt_check(answer, read, body):
    for given in (answer(400, body), read(400, body)):
        assert given.taken is Taken.COULDNT_CHECK
        assert given.refusal is None


@pytest.mark.parametrize("body", [COULDNT, {"error": {"code": 503}}])
def test_a_503_couldnt_check(answer, read, body):
    for given in (answer(503, body), read(503, body)):
        assert given.taken is Taken.COULDNT_CHECK


def test_a_refused_credential_couldnt_check_naming_the_credential(answer, read):
    for given in (answer(403, {"error": {}}), read(403, {"error": {}})):
        assert given.taken is Taken.COULDNT_CHECK
        assert given.refusal is None
        assert "Change Manager's credential" in given.reason


@pytest.mark.parametrize("status", [201, 204, 401, 404, 405, 409, 422, 500, 502, 504])
def test_any_other_status_couldnt_check(answer, read, status):
    for given in (answer(status, STORED), read(status, STORED)):
        assert given.taken is Taken.COULDNT_CHECK
        assert str(status) in given.reason


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"",
        b'{"taken": "stored", "taken": "stored"}',
        b'{"taken": NaN}',
        b"\xff\xfe",
        b"[" * 100_000,
    ],
)
def test_a_body_that_isnt_json_couldnt_check(answer, read, body):
    for given in (answer(200, body), read(200, body)):
        assert given.taken is Taken.COULDNT_CHECK


@pytest.mark.parametrize("body", [{}, COULDNT, refused_body("NOT_AN_ANSWER"), STORED | {"x": 1}])
def test_a_stored_answer_is_only_its_one_body(answer, body):
    assert answer(200, body).taken is Taken.COULDNT_CHECK


@pytest.mark.parametrize("raised", [OSError("down"), TimeoutError("slow"), RuntimeError("odd")])
def test_no_answer_from_the_guard_couldnt_check_naming_its_type(
    caller, instance, token, version, raised
):
    instance.raises = raised
    for given in (read_work(caller, token), caller.answer(token, version, Choice.REFUSE)):
        assert given.taken is Taken.COULDNT_CHECK
        assert NoAnswer.__name__ in given.reason


def test_a_redirect_couldnt_check(answer, read):
    for given in (answer(302, STORED), read(302, STORED)):
        assert given.taken is Taken.COULDNT_CHECK
