"""Rule 7, the Warden's login's part: the Warden's token never answers for a client (D-128).

The Warden signs in through the client's login service, but to the system-wide view: a token made
for it is the Warden's, and a token made for the client's Change Manager is a client's. Each
checker accepts only its own audience and its own login.
"""

import pytest

from sds.identity_and_secrets.login_tokens import Checked, Refusal
from sds.orchestrator.actors import Actor, ActorKind
from tests.identity_and_secrets.conftest import AUDIENCE, LOGIN
from tests.identity_and_secrets.wardens_login.conftest import THE_WARDENS_LOGIN, WARDENS_AUDIENCE


def test_rule_7_a_token_for_the_clients_change_manager_naming_the_warden_is_refused(
    wardens_checker, login_service
):
    token = login_service.token(login_service.claims(aud=AUDIENCE, sub=THE_WARDENS_LOGIN))
    answer = wardens_checker.check(token)
    assert answer.answer is Checked.REFUSED
    assert answer.refusal is Refusal.NOT_FOR_THIS_AUDIENCE


def test_rule_7_a_clients_token_is_refused_by_the_wardens_checker(wardens_checker, login_service):
    answer = wardens_checker.check(login_service.token())
    assert answer.answer is Checked.REFUSED


def test_rule_7_a_wardens_token_is_refused_by_the_clients_checker(checker, wardens_token):
    answer = checker.check(wardens_token)
    assert answer.answer is Checked.REFUSED


def test_rule_7_a_token_for_the_wardens_view_naming_the_client_is_refused(
    wardens_checker, login_service
):
    token = login_service.token(login_service.claims(aud=WARDENS_AUDIENCE, sub=LOGIN))
    answer = wardens_checker.check(token)
    assert answer.answer is Checked.REFUSED
    assert answer.refusal is Refusal.NOT_THE_LOGIN


@pytest.mark.parametrize("someone", [LOGIN, THE_WARDENS_LOGIN.upper(), f"{THE_WARDENS_LOGIN} "])
def test_rule_7_the_wardens_checker_accepts_only_the_wardens_one_login(
    wardens_checker, login_service, someone
):
    token = login_service.token(login_service.claims(aud=WARDENS_AUDIENCE, sub=someone))
    assert wardens_checker.check(token).refusal is Refusal.NOT_THE_LOGIN


def test_rule_7_the_one_the_wardens_checker_accepts_is_the_warden(wardens_checker, wardens_token):
    assert wardens_checker.check(wardens_token).actor == Actor(ActorKind.WARDEN, THE_WARDENS_LOGIN)
