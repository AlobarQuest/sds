"""The contract between the caller and its instance (build quality 4), through the real web
application: the caller reads the record, recomputes each version's fingerprint from the content
that came over the wire, and the answers it sends are stored as the person's, tied to that
fingerprint."""

from dataclasses import replace

from sds.change_manager.caller import Choice
from sds.identity_and_secrets.values import SecretValue
from sds.instance.web import wire
from sds.intake.answers import Refusal, Taken
from sds.orchestrator.entries import Answer, Answered
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION, VERSION_WITH_A_DEPENDENCY
from tests.change_manager.conftest import read_page, read_work
from tests.decide.conftest import WHO_ANSWERED

# A model proposes the version of a request, so it holds no kind of change; its dependency is a
# part that a JSON round trip could lose.
WITH_A_DEPENDENCY = replace(VERSION_WITH_A_DEPENDENCY, kind=None)

FIRST = "work-to-approve"
SECOND = "work-to-refuse"


def answered(record, work):
    return [entry for entry in record.entries(work) if type(entry) is Answered]


def test_the_fingerprint_round_trips_on_the_instances_reply(at_decide, real_caller, token):
    at_decide(FIRST, VERSION)
    at_decide(SECOND, WITH_A_DEPENDENCY)
    [first], [second] = (
        read_work(real_caller, token, name).given.versions for name in (FIRST, SECOND)
    )
    assert first.fingerprint == fingerprint(VERSION)
    assert second.fingerprint == fingerprint(WITH_A_DEPENDENCY)
    assert first.content == VERSION.content()
    assert second.content == WITH_A_DEPENDENCY.content()


def test_an_approval_and_a_refusal_are_stored_as_the_persons_tied_to_the_fingerprint(
    at_decide, real_caller, token, record
):
    at_decide(FIRST, VERSION)
    at_decide(SECOND, WITH_A_DEPENDENCY)
    [first], [second] = (
        read_work(real_caller, token, name).given.versions for name in (FIRST, SECOND)
    )
    assert first.may_answer is True and second.may_answer is True

    approved = real_caller.answer(token, first, Choice.APPROVE)
    refused = real_caller.answer(token, second, Choice.REFUSE, "Not this month, é.")

    assert approved.taken is Taken.STORED, approved.reason
    assert refused.taken is Taken.STORED, refused.reason
    [approval] = answered(record, FIRST)
    assert (approval.by, approval.number, approval.answer) == (WHO_ANSWERED, 1, Answer.APPROVE)
    assert approval.fingerprint == fingerprint(VERSION)
    assert approval.reason is None
    [refusal] = answered(record, SECOND)
    assert (refusal.by, refusal.answer, refusal.reason) == (
        WHO_ANSWERED,
        Answer.REFUSE,
        "Not this month, é.",
    )
    assert refusal.fingerprint == fingerprint(WITH_A_DEPENDENCY)


def test_an_answered_version_reads_as_one_the_person_may_not_answer(at_decide, real_caller, token):
    at_decide(FIRST, VERSION)
    [version] = read_work(real_caller, token, FIRST).given.versions
    real_caller.answer(token, version, Choice.APPROVE)
    [again] = read_work(real_caller, token, FIRST).given.versions
    assert again.may_answer is False
    assert again.refusal is not None


def test_a_token_the_instance_doesnt_know_is_refused_by_name(at_decide, real_caller, token):
    at_decide(FIRST, VERSION)
    other = SecretValue(token.reveal() + "x")
    for read in (read_page(real_caller, other), read_work(real_caller, other, FIRST)):
        assert (read.taken, read.refusal) == (Taken.REFUSED, Refusal.LOGIN_REFUSED)


def test_a_page_lists_each_work_with_whether_it_waits_for_the_person(at_decide, real_caller, token):
    at_decide(FIRST, VERSION)
    at_decide(SECOND, VERSION)
    [version] = read_work(real_caller, token, FIRST).given.versions
    real_caller.answer(token, version, Choice.APPROVE)
    read = read_page(real_caller, token)
    assert read.taken is Taken.STORED, read.reason
    waiting = {work.work: work.waits_for for work in read.given.works}
    assert waiting == {FIRST: None, SECOND: wire.THE_CLIENT}
    assert [work.work for work in read.given.waiting] == [SECOND]


def test_a_name_with_no_work_and_a_member_with_no_onboarding_are_refused_by_name(
    at_decide, real_caller, token
):
    at_decide(FIRST, VERSION)
    none = read_work(real_caller, token, "work-made-up-never")
    assert (none.taken, none.refusal) == (Taken.REFUSED, Refusal.NO_SUCH_WORK)
    none = real_caller.read_onboarding(wire.CLIENTS_READS, token, "member-1")
    assert (none.taken, none.refusal) == (Taken.REFUSED, Refusal.NO_ONBOARDING)
