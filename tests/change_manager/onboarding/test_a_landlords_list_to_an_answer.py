"""From a list the landlord's own code makes, through `sds-onboard`, to the client's page and their
answer. The landlord, the command, and Change Manager are the real ones, over the tests' fakes."""

import json
from urllib.parse import urlencode

import pytest
import structlog

from sds.change_manager.answer_form import CHOICE, FINGERPRINT, REASON
from sds.change_manager.sign_in_parts import ONBOARDING_PATH
from sds.instance.onboard_member import AWAITING_THE_CLIENT, REFUSED, main
from sds.instance.web import wire
from sds.members_and_directives.onboard import Onboarding
from sds.members_and_directives.readiness_checks import Readers
from sds.orchestrator.entries import Answer
from sds.record.onboardings import Onboardings
from tests.change_manager.conftest import CHANGE_MANAGER_BASE
from tests.change_manager.onboarding.conftest import FORM, answers
from tests.change_manager.test_pages import Page
from tests.instance.start.conftest import values
from tests.landlord.take_over.conftest import APP, DATABASE, SECRET, taking
from tests.members_and_directives.onboarding.conftest import NOW, PERSON, FakeLandlord
from tests.members_and_directives.onboarding.take_over.conftest import (
    APP_ID,
    DATABASE_ID,
    TAKES_OVER,
    text_of,
)
from tests.members_and_directives.readiness.conftest import (
    FakeApp,
    FakeDeploys,
    FakePush,
    FakeRepository,
)

__all__ = ["taking", "values"]

FILE = (
    TAKES_OVER.replace(APP_ID, APP)
    .replace(DATABASE_ID, DATABASE)
    .replace('"example-owner"', '"made-up-owner"')
    .replace('"example-app"', '"shop"')
)
PAGE = f"{ONBOARDING_PATH}/app-a"


@pytest.fixture
def onboardings(member_record):
    """The onboardings of the client the landlord's list is of."""
    return Onboardings("client-a", member_record, member_record)


@pytest.fixture
def command(tmp_path, values, member_record, capsys):
    """Runs `sds-onboard` with the landlord's file; gives its exit code and all it printed."""
    settings, footprint = tmp_path / "settings.toml", tmp_path / "footprint.toml"
    settings.write_text("".join(f"{name} = {value}\n" for name, value in values.items()))
    footprint.write_text(FILE)
    app = FakeApp()
    readers = Readers(
        FakeRepository(),
        app.read_running_commit,
        app.read_health,
        app.read_https,
        FakePush().ran,
        FakeDeploys().before,
    )
    parts = Onboarding(member_record, FakeLandlord(), lambda footprint: readers)

    def run(kept):
        argv = ["--settings", str(settings), "--footprint", str(footprint), "--by", PERSON]
        capsys.readouterr()
        code = main(
            [*argv, "--take-over", str(kept)], parts_of=lambda *given: parts, now=lambda: NOW
        )
        said = capsys.readouterr()
        return code, said.out + said.err

    yield run
    structlog.reset_defaults()


def test_the_landlords_list_reaches_the_client_whose_answer_names_its_fingerprint(
    taking, command, client, cookie, member_record, at_decide_once
):
    taking.run()
    kept = taking.state / "take-overs" / f"client-a.{APP}.json"
    codes = [command(kept)[0] for _ in range(2)]
    assert codes == [AWAITING_THE_CLIENT, AWAITING_THE_CLIENT]
    [proposed] = member_record.kept
    assert proposed.take_over.list_fingerprint.sha256 == taking.kept()["fingerprint"]

    page = Page(client.get(PAGE, headers=cookie).text)
    for said in (
        f"The app Made-up shop (at the hosting: {APP})",
        f"database-resource-1 (at the hosting: {DATABASE}): PostgreSQL.",
        "Backups: Ready. It's on once SDS has taken the app over. Until then, it stays as it is",
        "An app or a database listed here as one that exists is one SDS would take over.",
        "They don't cover its storage",
    ):
        assert said in page.text
    [form] = page.answer_forms()
    [given] = [each["value"] for each in form["inputs"] if each["name"] == FINGERPRINT]
    assert given == str(proposed.fingerprint)
    body = urlencode({FINGERPRINT: given, CHOICE: wire.APPROVE, REASON: ""}).encode()
    headers = {**cookie, "Origin": CHANGE_MANAGER_BASE, "Content-Type": FORM}
    assert client.post(f"{PAGE}/answer", content=body, headers=headers).status_code == 303
    [approval] = answers(member_record)
    assert (approval.fingerprint, approval.answer) == (proposed.fingerprint, Answer.APPROVE)


def test_a_backup_that_isnt_proven_is_on_the_page_with_why(
    taking, command, client, cookie, at_decide_once
):
    taking.docker.failing = {"pinned_image"}
    taking.run()
    kept = taking.state / "take-overs" / f"client-a.{APP}.json"
    assert command(kept)[0] == AWAITING_THE_CLIENT
    text = Page(client.get(PAGE, headers=cookie).text).text
    assert (
        "SDS couldn't read whether the database database-resource-1 can be backed up: whether its"
        " backup restores couldn't be checked"
    ) in text
    assert "since its backup isn't proven to restore: database-resource-1." in text


def test_a_login_put_in_an_address_is_in_no_output_or_record(
    taking, command, member_record, tmp_path
):
    taking.run()
    listed = taking.kept()
    listed["list"]["domains"] = [f"https://name:{SECRET}@shop.example.test"]
    given = tmp_path / "given.json"
    given.write_text(text_of(listed))
    code, said = command(given)
    assert code == REFUSED
    assert "login" in json.loads(said)["reason"]
    assert SECRET not in said
    assert member_record.kept == []


def test_a_list_that_cant_be_read_is_refused_naming_the_errors_type(command, tmp_path):
    code, said = command(tmp_path / "none.json")
    assert code == REFUSED
    assert json.loads(said)["reason"] == "the landlord's list can't be read: FileNotFoundError"
