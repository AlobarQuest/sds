"""The Warden's page shows each onboarding proposed, its content and the client's answer, with no
form: in Phase 2 the Warden's view is for viewing (D-174)."""

from dataclasses import replace

from sds.change_manager.sign_in_parts import SIGN_OUT_PATH, WARDENS_PATH
from sds.instance.web import wire
from sds.instance.web.record_reply import onboarding_reply
from sds.record.member_entries import MemberName
from sds.record.onboardings import ShownOnboarding
from sds.record.samples import onboarding_approved
from tests.change_manager.test_pages import Page
from tests.change_manager.wardens_view.conftest import as_the_warden, got

MEMBER = MemberName(client="client-1", name="member-1")


def test_the_wardens_page_shows_the_onboarding_and_its_answer_with_no_form(
    change_manager, instance, read_body, wardens_session
):
    proposed, approval = onboarding_approved(MEMBER)
    shown = ShownOnboarding(proposed=proposed, answer=replace(approval, reason="Fine."))
    read_body[wire.ONBOARDINGS] = [onboarding_reply(shown)[wire.ONBOARDING]]
    instance.replies(200, read_body)
    listed = Page(got(change_manager, WARDENS_PATH, **as_the_warden(wardens_session)).text)
    assert "Waiting for the client" not in listed.text.split("Work waiting")[0]
    [link] = [link for link in listed.links if "/onboarding/" in link]
    response = got(change_manager, link, **as_the_warden(wardens_session))
    assert response.status_code == 200
    page = Page(response.text)
    assert "Onboarding: member-1" in page.text
    assert str(proposed.fingerprint) in page.text
    assert "Deploy: a health address. It's added outside SDS." in page.text
    assert "The client approved this onboarding." in page.text
    assert "The answer is from: the client" in page.text
    assert [form["action"] for form in page.forms] == [SIGN_OUT_PATH]
