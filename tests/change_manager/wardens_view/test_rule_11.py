"""Rule 11, the Warden's view's part: the record names who acted, and viewing isn't acting. The
Warden's page, against the real instance, reads the record and adds nothing to it, so the record
names no one for it; the instance names the Warden only for an act."""

import secrets

from sqlalchemy import create_engine

from sds.change_manager.caller import Caller
from sds.checks.result import Answer, Result
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.heartbeat import SetUp
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.values import SecretValue, fingerprint_of
from sds.instance.web.application import web_application
from sds.instance.web.wire import WARDENS_READS
from sds.intake.answers import Taken
from sds.modules.alert_hub.sender import AlertSender
from tests.change_manager.conftest import INSTANCE, ToTheApplication, to_the_instance
from tests.decide.conftest import KnowsOneToken
from tests.identity_and_secrets.placed_file.conftest import source_of
from tests.instance.conftest import HOST as ALERTS_HOST
from tests.instance.conftest import MADE_UP_TOKEN, MadeUpAlertHub
from tests.instance.web.conftest import BUILD, LOOK, UNUSED_DATABASE, ErrorSetup
from tests.orchestrator.close.conftest import KnowsOneToken as NamesTheWarden
from tests.orchestrator.conftest import Flow
from tests.record.reading.conftest import PORTFOLIO


def test_rule_11_the_wardens_read_adds_nothing_to_the_record(
    record, onboardings, at_decide, wardens_token, credential_text
):
    at_decide("work-made-up-1")
    kept = list(record.kept)
    alerts = AlertSender(
        ALERTS_HOST,
        SecretValue(MADE_UP_TOKEN),
        Outbound(MadeUpAlertHub(), sleep=lambda seconds: None),
        timeout=5.0,
    )
    application = web_application(
        BUILD,
        create_engine(UNUSED_DATABASE),
        alerts,
        ErrorSetup(),
        checker=KnowsOneToken(SecretValue(f"made-up-other-{secrets.token_hex(16)}")),
        wardens_checker=NamesTheWarden(wardens_token),
        credential=ChangeManagerCredential([fingerprint_of(credential_text)]),
        record=record,
        members=lambda: PORTFOLIO,
        onboardings=onboardings,
        clock=lambda: max(entry.at for entry in record.kept),
        limits=Flow().limits,
        draft_tries=Flow().draft_tries,
        alerts=lambda: Result("alerts", Answer.PASSED),
        runner=lambda: LOOK,
        heartbeat=lambda: SetUp.SET_UP,
    )
    caller = Caller(
        INSTANCE,
        to_the_instance(ToTheApplication(application)),
        source_of(SecretValue(credential_text)),
    )
    page = caller.read_page(WARDENS_READS, wardens_token, 1)
    assert page.taken is Taken.STORED
    assert page.given is not None
    assert [work.work for work in page.given.works] == ["work-made-up-1"]
    one = caller.read_work(WARDENS_READS, wardens_token, "work-made-up-1")
    assert one.given is not None
    assert one.given.work == "work-made-up-1"
    assert record.kept == kept
