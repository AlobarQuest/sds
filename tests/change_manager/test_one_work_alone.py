"""A work's page, an answer, an acceptance, and an exposed credential's mark each read the work they
name and no other, through the real instance, however many works the record holds. An onboarding's
page reads no work."""

import time
from urllib.parse import urlencode

import pytest

from sds.change_manager.acceptance_form import ACCEPTANCE
from sds.change_manager.answer_form import CHOICE, FINGERPRINT
from sds.change_manager.application import change_manager_application
from sds.change_manager.exposure_pages import EXPOSURE, MARK_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE
from sds.instance.web import wire
from sds.orchestrator.entries import Accepted, Answered
from sds.orchestrator.exposures import Exposed, MarkedRotated, exposure_work
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION
from tests.change_manager.conftest import BUILD, CHANGE_MANAGER_BASE, client_of
from tests.orchestrator.conftest import START, Flow, InMemoryRecord

AT_DECIDE = "work-at-decide"
AT_THE_GATE = "work-at-the-gate"
NOTICE = exposure_work("client-1", "found in a made-up log")


class RemembersWhatsRead(InMemoryRecord):
    """The in-memory record, which keeps the name of each work read, and each page asked for."""

    def __init__(self):
        super().__init__()
        self.read = []

    def entries(self, work):
        self.read.append(work)
        return super().entries(work)

    def page(self, number, people, arrived_before):
        self.read.append(f"page {number}")
        return super().page(number, people, arrived_before)


@pytest.fixture
def record():
    return RemembersWhatsRead()


@pytest.fixture
def client(parts, pending, sessions, real_caller, wardens):
    return client_of(
        change_manager_application(
            BUILD,
            sign_in_parts=parts,
            pending=pending,
            sessions=sessions,
            caller=real_caller,
            wardens=wardens,
        )
    )


@pytest.fixture
def cookie(sessions, token):
    return {"Cookie": f"{SESSION_COOKIE}={sessions.begin(token, int(time.time()) + 600)}"}


@pytest.fixture(autouse=True)
def a_record_of_several(record, at_decide, waiting_for_acceptance):
    at_decide(AT_DECIDE)
    at_decide("work-another")
    waiting_for_acceptance(AT_THE_GATE)
    record.add(
        Exposed(
            work=NOTICE,
            stage=Stage.INTAKE,
            round=1,
            by=Flow.module_actor,
            at=START,
            client="client-1",
            secret="model_secret",
            fact="found in a made-up log",
        )
    )
    record.read.clear()


@pytest.fixture
def post(client, cookie):
    def posted(path, **fields):
        headers = {
            **cookie,
            "Origin": CHANGE_MANAGER_BASE,
            "Content-Type": "application/x-www-form-urlencoded",
        }
        return client.post(path, content=urlencode(fields).encode(), headers=headers)

    return posted


def added(record, kind):
    return [entry.work for entry in record.kept if type(entry) is kind]


def test_a_works_page_reads_that_work_alone(client, cookie, record):
    response = client.get(f"/works/{AT_DECIDE}", headers=cookie)
    assert response.status_code == 200
    assert set(record.read) == {AT_DECIDE}


def test_an_answer_reads_the_work_it_answers_alone(post, record):
    approve = {FINGERPRINT: str(fingerprint(VERSION)), CHOICE: wire.APPROVE}
    response = post(f"/works/{AT_DECIDE}/versions/1/answer", **approve)
    assert response.status_code == 303
    assert added(record, Answered)[-1] == AT_DECIDE
    assert set(record.read) == {AT_DECIDE}


def test_an_acceptance_reads_the_work_it_accepts_alone(post, record):
    response = post(f"/works/{AT_THE_GATE}/rounds/1/acceptance", **{ACCEPTANCE: wire.ACCEPT})
    assert response.status_code == 303
    assert added(record, Accepted) == [AT_THE_GATE]
    assert set(record.read) == {AT_THE_GATE}


def test_a_mark_reads_its_notice_alone(post, record):
    assert post(MARK_PATH, **{EXPOSURE: NOTICE}).status_code == 303
    assert added(record, MarkedRotated) == [NOTICE]
    assert set(record.read) == {NOTICE}


def test_an_onboardings_page_reads_no_work(client, cookie, record):
    assert client.get("/onboarding/member-1", headers=cookie).status_code == 404
    assert record.read == []


@pytest.mark.parametrize(
    "path",
    ["/works/work-never-added", f"/works/{NOTICE}", "/works/", "/works/%00", "/works/a%2F.."],
)
def test_a_name_no_work_goes_by_has_no_page(client, cookie, path):
    assert client.get(path, headers=cookie).status_code == 404


def test_an_answer_to_an_exposures_notice_is_a_404_that_adds_nothing(post, record):
    kept = list(record.kept)
    assert post(f"/works/{NOTICE}/rounds/1/acceptance", **{ACCEPTANCE: "accept"}).status_code == 404
    assert post(MARK_PATH, **{EXPOSURE: AT_DECIDE}).status_code == 404
    assert record.kept == kept
