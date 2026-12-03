"""The path's conformance check: on the path, on both records, and on paths that break one part."""

from dataclasses import replace

import pytest

from sds.checks.result import Answer
from sds.intake.add_a_request import add_a_request
from sds.intake.answers import STORED, Refusal, Taken, couldnt_check, refused
from sds.intake.request_conformance import check_add_a_request
from sds.members_and_directives.people import Portfolio
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Requested
from sds.orchestrator.stages import Stage


def test_the_path_meets_its_contract_in_memory(work_record, request_named):
    result = check_add_a_request(add_a_request, work_record, request_named)
    assert result.answer is Answer.PASSED, result.reason


def test_the_path_meets_its_contract_on_postgresql(postgres_work_record, request_named):
    result = check_add_a_request(add_a_request, postgres_work_record, request_named)
    assert result.answer is Answer.PASSED, result.reason


def _entry(request, by):
    return Requested(
        work=request.name,
        stage=Stage.INTAKE,
        round=1,
        by=by,
        at=request.at,
        text=request.text,
        client="request-check-client",
        member=request.member,
    )


def _takes_the_actor_from_what_arrives(record, checker, members, request):
    """Names whoever the request's own name says, not whom the checker names."""
    answer = add_a_request(record, checker, members, request)
    if answer.taken is Taken.STORED:
        record.kept[-1] = replace(
            record.kept[-1], by=Actor(ActorKind.PERSON_AT_THE_CLIENT, request.name)
        )
    return answer


def _stores_when_the_login_couldnt_be_checked(record, checker, members, request):
    answer = add_a_request(record, checker, members, request)
    if answer.taken is Taken.COULDNT_CHECK and request.text.strip():
        record.add(_entry(request, Actor(ActorKind.PERSON_AT_THE_CLIENT, "someone")))
        return STORED
    return answer


def _stores_when_the_login_is_refused(record, checker, members, request):
    answer = add_a_request(record, checker, members, request)
    if answer.refusal is Refusal.LOGIN_REFUSED:
        record.add(_entry(request, Actor(ActorKind.PERSON_AT_THE_CLIENT, "someone")))
        return STORED
    return answer


def _keeps_the_token_in_the_entry(record, checker, members, request):
    answer = add_a_request(record, checker, members, request)
    if answer.taken is Taken.STORED:
        kept = record.kept[-1]
        record.kept[-1] = replace(kept, text=f"{kept.text} {request.token.reveal()}")
    return answer


def _gives_a_repeat_as_a_conflict(record, checker, members, request):
    if getattr(request, "name", None) and record.entries(request.name):
        return refused(Refusal.ANOTHER_REQUEST)
    return add_a_request(record, checker, members, request)


def _gives_a_conflict_as_another_refusal(record, checker, members, request):
    answer = add_a_request(record, checker, members, request)
    if answer.refusal is Refusal.ANOTHER_REQUEST:
        return refused(Refusal.CANT_BE_KEPT)
    return answer


def _repeats_the_secret(record, checker, members, request):
    answer = add_a_request(record, checker, members, request)
    if answer.refusal is Refusal.A_SECRET:
        return replace(answer, reason=f"{answer.reason}: {request.text} {request.name}")
    return answer


def _lets_a_blank_name_through(record, checker, members, request):
    if getattr(request, "name", None) == " ":
        return STORED
    return add_a_request(record, checker, members, request)


def _stores_when_the_record_fails(record, checker, members, request):
    answer = add_a_request(record, checker, members, request)
    return STORED if answer.taken is Taken.COULDNT_CHECK else answer


def _stores_under_another_works_name(record, checker, members, request):
    answer = add_a_request(record, checker, members, request)
    if answer.refusal is Refusal.ANOTHER_WORK:
        record.kept.append(_entry(request, Actor(ActorKind.PERSON_AT_THE_CLIENT, "someone")))
        return STORED
    return answer


def _stores_any_member(record, checker, members, request):
    answer = add_a_request(record, checker, members, request)
    if answer.refusal is Refusal.NOT_A_MEMBER:
        record.add(_entry(request, Actor(ActorKind.PERSON_AT_THE_CLIENT, "someone")))
        return STORED
    return answer


def _repeats_the_member(record, checker, members, request):
    answer = add_a_request(record, checker, members, request)
    if answer.refusal is Refusal.NOT_A_MEMBER:
        return replace(answer, reason=f"{answer.reason}: {request.member}")
    return answer


def _stores_when_the_members_cant_be_read(record, checker, members, request):
    answer = add_a_request(record, checker, members, request)
    if answer.taken is Taken.COULDNT_CHECK and type(members) is not Portfolio:
        record.add(_entry(request, Actor(ActorKind.PERSON_AT_THE_CLIENT, "someone")))
        return STORED
    return answer


def _reads_the_members_before_the_token(record, checker, members, request):
    if type(members) is not Portfolio:
        return couldnt_check("the client's members can't be read")
    return add_a_request(record, checker, members, request)


def _names_another_member(record, checker, members, request):
    answer = add_a_request(record, checker, members, request)
    if answer.taken is Taken.STORED:
        record.kept[-1] = replace(record.kept[-1], member="request-check-member-2")
    return answer


def _checks_no_member(record, checker, members, request):
    if getattr(request, "member", None) == "request-check-member-3":
        return STORED
    return add_a_request(record, checker, members, request)


def _gives_something_else(record, checker, members, request):
    add_a_request(record, checker, members, request)
    return "stored"


def _raises(record, checker, members, request):
    raise RuntimeError("the path stopped")


@pytest.mark.parametrize(
    ("path", "answer"),
    [
        (_takes_the_actor_from_what_arrives, Answer.FAILED),
        (_stores_when_the_login_couldnt_be_checked, Answer.FAILED),
        (_stores_when_the_login_is_refused, Answer.FAILED),
        (_keeps_the_token_in_the_entry, Answer.FAILED),
        (_gives_a_repeat_as_a_conflict, Answer.FAILED),
        (_gives_a_conflict_as_another_refusal, Answer.FAILED),
        (_repeats_the_secret, Answer.FAILED),
        (_lets_a_blank_name_through, Answer.FAILED),
        (_stores_when_the_record_fails, Answer.FAILED),
        (_stores_under_another_works_name, Answer.FAILED),
        (_stores_any_member, Answer.FAILED),
        (_repeats_the_member, Answer.FAILED),
        (_stores_when_the_members_cant_be_read, Answer.FAILED),
        (_reads_the_members_before_the_token, Answer.FAILED),
        (_names_another_member, Answer.FAILED),
        (_checks_no_member, Answer.FAILED),
        (_gives_something_else, Answer.FAILED),
        (_raises, Answer.COULDNT_CHECK),
    ],
    ids=lambda value: getattr(value, "__name__", "").strip("_") or None,
)
def test_a_path_that_breaks_one_part_doesnt_pass(work_record, request_named, path, answer):
    assert check_add_a_request(path, work_record, request_named).answer is answer
