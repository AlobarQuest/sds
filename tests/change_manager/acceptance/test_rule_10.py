"""Rule 10, through Change Manager's page and the real instance: a person signed in at the login
service accepts a round of work they asked for, and the record holds the acceptance at Release in
that round as that person's (rule 31); or they don't accept it, with a reason, and the work ends
with f1's lines (D-132). Step 5's "done when" for the client's acceptance."""

from urllib.parse import quote, urlencode

from sds.change_manager.sign_in_parts import WORKS_PATH
from sds.instance.web import wire
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Accepted, NotAccepted, Outcome
from sds.orchestrator.stages import Stage
from sds.watch_and_report.stage import NOTHING_LINE
from tests.change_manager.acceptance.conftest import Forms
from tests.change_manager.conftest import CHANGE_MANAGER_BASE
from tests.identity_and_secrets.conftest import LOGIN
from tests.orchestrator.not_accepted.conftest import ENDED, later_lines

FORM = "application/x-www-form-urlencoded"
REASON = "made-up: the report isn't the one we asked for"


def sent_through_the_page(client, cookie, work, answer, reason=None):
    """The work's page, and the acceptance form for `answer` posted as the page gives it."""
    page = client.get(f"{WORKS_PATH}/{quote(work, safe='')}", headers=cookie)
    assert page.status_code == 200
    [form] = [
        form
        for form in Forms(page.text).acceptance_forms()
        if {"name": "acceptance", "type": "hidden", "value": answer} in form["inputs"]
    ]
    fields = {given["name"]: given.get("value", "") for given in form["inputs"]}
    if reason is not None:
        fields["reason"] = reason
    return client.post(
        form["action"],
        content=urlencode(fields).encode(),
        headers={**cookie, "Origin": CHANGE_MANAGER_BASE, "Content-Type": FORM},
    )


def test_rule_10_a_signed_in_person_accepts_and_the_record_holds_it_as_theirs(
    signed_in, real_caller_checking_logins, waiting_for_acceptance, record
):
    work = "work-made-up-to-accept"
    flow = waiting_for_acceptance(work)
    round = flow.visits()[-1][1]
    client, cookie = signed_in(real_caller_checking_logins)

    sent = sent_through_the_page(client, cookie, work, wire.ACCEPT)

    assert sent.status_code == 303
    assert sent.headers["location"] == f"{WORKS_PATH}/{quote(work, safe='')}"
    [entry] = [entry for entry in record.entries(work) if type(entry) is Accepted]
    assert (entry.stage, entry.round) == (Stage.RELEASE, round)
    assert entry.by == Actor(ActorKind.PERSON_AT_THE_CLIENT, LOGIN)
    flow.step()
    assert flow.visits()[-1] == (Stage.RELEASE, round)


def test_rule_10_a_signed_in_person_doesnt_accept_with_a_reason_and_the_work_ends(
    signed_in, real_caller_checking_logins, waiting_for_acceptance, record
):
    work = "work-made-up-not-to-accept"
    flow = waiting_for_acceptance(work)
    round = flow.visits()[-1][1]
    client, cookie = signed_in(real_caller_checking_logins)

    sent = sent_through_the_page(client, cookie, work, wire.NOT_ACCEPT, REASON)

    assert sent.status_code == 303
    [entry] = [entry for entry in record.entries(work) if type(entry) is NotAccepted]
    assert (entry.stage, entry.round, entry.reason) == (Stage.RELEASE, round, REASON)
    assert entry.by == Actor(ActorKind.PERSON_AT_THE_CLIENT, LOGIN)
    flow.join_watch_and_report()
    assert flow.run().kind is StepKind.FINISHED
    assert (Stage.RELEASE, round) not in flow.visits()
    assert later_lines(flow) == [
        (Stage.RELEASE, round, Outcome.NOTHING_NEEDED, ENDED),
        (Stage.WATCH_AND_REPORT, round, Outcome.NOTHING_NEEDED, NOTHING_LINE),
    ]


def test_rule_10_the_page_offers_no_acceptance_once_the_round_has_its_answer(
    signed_in, real_caller_checking_logins, waiting_for_acceptance
):
    work = "work-made-up-accepted-once"
    waiting_for_acceptance(work)
    client, cookie = signed_in(real_caller_checking_logins)
    assert sent_through_the_page(client, cookie, work, wire.ACCEPT).status_code == 303
    page = client.get(f"{WORKS_PATH}/{quote(work, safe='')}", headers=cookie)
    assert Forms(page.text).acceptance_forms() == []
