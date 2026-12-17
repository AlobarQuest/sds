"""Rule 23, this area's part: a held value never shows, and never goes on a command line.

What reaches the record or a log is the code that writes there; here the value can't be shown by
accident, can be named by fingerprint, and can be scrubbed from text.

The login token's part: the token is a credential, so it never shows. Not in an answer, its
reason, or its `repr`; not in an error's text; and never sent anywhere. No claim's value or key id
from the token shows either. The sign-in check's answers and errors show neither the token, nor
the nonce given or claimed, nor the login its `sub` names.
"""

import copy
import logging
import pickle
import secrets
from dataclasses import fields

import jwt
import pytest

from sds.checks.secret_shapes import kinds_in
from sds.identity_and_secrets.commands import command
from sds.identity_and_secrets.inventory import INVENTORY
from sds.identity_and_secrets.login_settings import login_token_checker
from sds.identity_and_secrets.login_tokens import (
    Checked,
    CheckerRefusedError,
    LoginTokenChecker,
    Part,
    SignedIn,
)
from sds.identity_and_secrets.machine_callers import (
    MachineCallers,
    MachineCredential,
    NotAMachineCaller,
)
from sds.identity_and_secrets.outbound import HeaderSecret, Outbound, Refused, Reply
from sds.identity_and_secrets.store import Read, StoreAnswer
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.instance.setting_names import is_a_name
from sds.instance.settings import SettingsRefusedError
from sds.orchestrator.actors import ActorKind
from tests.identity_and_secrets.conftest import AUDIENCE, ISSUER, KEYS_ADDRESS, LOGIN, by_hand


def shown(held):
    return [
        str(held),
        repr(held),
        f"{held}",
        f"{held!r}",
        f"{held:>40}",
        format(held, "s"),
        str([held]),
        str({"value": held}),
    ]


def test_rule_23_a_held_value_never_shows_as_text(held):
    for text in shown(held):
        assert held.reveal() not in text


def test_rule_23_a_held_value_never_shows_in_a_formatted_log_line(held):
    record = logging.LogRecord(
        "sds", logging.INFO, __file__, 1, "read %s, as %r", (held, held), None
    )
    line = logging.Formatter("%(levelname)s %(message)s").format(record)
    assert held.reveal() not in line
    assert held.fingerprint.sha256 in line


@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_rule_23_a_held_value_is_never_pickled(held, protocol):
    with pytest.raises(TypeError, match="never"):
        pickle.dumps(held, protocol=protocol)


@pytest.mark.parametrize("make_a_copy", [copy.copy, copy.deepcopy])
def test_rule_23_a_held_value_is_never_copied_out(held, make_a_copy):
    with pytest.raises(TypeError, match="never"):
        make_a_copy(held)


def test_rule_23_a_held_value_has_no_attributes_to_list(held):
    with pytest.raises(TypeError):
        vars(held)


def test_rule_23_a_held_value_is_not_its_text(held):
    assert held != held.reveal()
    assert held.reveal() != held
    assert held.reveal() not in {held}


def test_rule_23_a_refused_value_isnt_repeated(held):
    padded = f" {held.reveal()} "
    with pytest.raises(ValueError) as refused:
        SecretValue(padded)
    assert held.reveal() not in str(refused.value)


def test_rule_23_scrub_replaces_every_held_value(held, other_held):
    text = f"tried {held.reveal()}, then {other_held.reveal()}, then {held.reveal()}"
    scrubbed = scrub(text, [held, other_held])
    assert held.reveal() not in scrubbed
    assert other_held.reveal() not in scrubbed


def test_rule_23_scrub_replaces_the_longer_value_first(held):
    longer = SecretValue(held.reveal() + "-and-more")
    assert longer.reveal() not in scrub(f"x {longer.reveal()} y", [held, longer])
    assert "-and-more" not in scrub(f"x {longer.reveal()} y", [held, longer])


def test_rule_23_a_store_answer_shows_no_value(held):
    answer = StoreAnswer("database_password", Read.THE_VALUE, value=held)
    assert held.reveal() not in repr(answer)
    assert held.reveal() not in str(answer)


def test_rule_23_a_held_value_is_refused_in_a_commands_arguments(held):
    with pytest.raises(ValueError, match="argument"):
        command(["tool", held], {})


def test_rule_23_a_held_values_text_is_refused_in_a_commands_arguments(held):
    with pytest.raises(ValueError, match="argument") as refused:
        command(["tool", f"--token={held.reveal()}"], {"TOKEN": held})
    assert held.reveal() not in str(refused.value)


def test_rule_23_a_held_value_passes_in_the_environment(held):
    built = command(["tool", "--read-token-from-environment"], {"TOKEN": held})
    assert built.arguments == ("tool", "--read-token-from-environment")
    assert built.environment() == {"TOKEN": held.reveal()}


def test_rule_23_a_command_shows_no_value(held):
    built = command(["tool"], {"TOKEN": held})
    assert held.reveal() not in repr(built)
    assert held.reveal() not in str(built)


def test_rule_23_a_refused_caller_isnt_told_the_credential(held, instance_actor):
    callers = MachineCallers([MachineCredential(held.fingerprint, instance_actor)])
    presented = "made-up-but-not-listed"
    with pytest.raises(NotAMachineCaller) as refused:
        callers.actor_for(presented)
    assert presented not in str(refused.value)


DISTINCT_LOGIN = "distinct-login-zq7"
DISTINCT_AUDIENCE = "distinct-audience-zq7"
DISTINCT_KEY_ID = "distinct-key-id-zq7"


def _shown_in_answer(answer) -> str:
    return " ".join([repr(answer), str(answer), answer.reason, repr(answer.refusal)])


def _cases(login_service):
    return [
        login_service.token(login_service.claims(sub=DISTINCT_LOGIN)),
        login_service.token(login_service.claims(aud=DISTINCT_AUDIENCE)),
        login_service.token(kid=DISTINCT_KEY_ID),
        login_service.token(login_service.claims(exp=1)),
        by_hand({"alg": DISTINCT_KEY_ID}, {"sub": DISTINCT_LOGIN}, b""),
    ]


def test_rule_23_no_answer_shows_the_token_or_its_values(checker, login_service):
    for token in _cases(login_service):
        answer = checker.check(token)
        shown = _shown_in_answer(answer)
        assert answer.answer is Checked.REFUSED
        for part in filter(None, [token.reveal(), *token.reveal().split(".")]):
            assert part not in shown
        for value in [DISTINCT_LOGIN, DISTINCT_AUDIENCE, DISTINCT_KEY_ID]:
            assert value not in shown


@pytest.mark.parametrize(
    "reply",
    [Reply(503, b""), Reply(200, b"not json"), Reply(200, b"{}"), OSError("no route")],
)
def test_rule_23_couldnt_check_shows_no_token(checker, login_service, keys_sender, reply):
    keys_sender.reply = reply
    token = login_service.token(login_service.claims(sub=DISTINCT_LOGIN))
    answer = checker.check(token)
    assert answer.answer is Checked.COULDNT_CHECK
    shown = _shown_in_answer(answer)
    assert token.reveal() not in shown
    assert DISTINCT_LOGIN not in shown


def test_rule_23_a_token_given_as_text_is_refused_without_repeating_it(checker, login_service):
    text = login_service.token().reveal()
    with pytest.raises(TypeError) as raised:
        checker.check(text)
    assert text not in str(raised.value)


def test_rule_23_the_token_is_never_sent(checker, login_service, keys_sender, outbound):
    token = login_service.token()
    checker.check(token)
    assert outbound.credentials == [None]
    for method, url, headers, body in keys_sender.sent:
        assert token.reveal() not in " ".join([method, url, *headers, *headers.values()])
        assert "Authorization" not in headers
        assert body is None


def test_rule_23_a_bad_setting_is_named_without_repeating_its_value(outbound):
    with pytest.raises(ValueError) as raised:
        LoginTokenChecker(
            issuer=ISSUER,
            keys_address=KEYS_ADDRESS,
            audience=AUDIENCE,
            login=f" {LOGIN}",
            person=ActorKind.PERSON_AT_THE_CLIENT,
            outbound=outbound,
        )
    assert LOGIN not in str(raised.value)
    assert "login" in str(raised.value)


HIDDEN = "hidden-9f3a"


@pytest.mark.parametrize(
    "keys_address",
    [
        f"https://{HIDDEN}.example.test/jwks/",
        f"https://login.example.test/{HIDDEN}/../jwks/",
        f"https://login.example.test/{HIDDEN}/%2e%2e/jwks/",
    ],
)
def test_rule_23_a_login_setting_the_checker_refuses_is_named_without_its_value(
    read_login_settings, outbound, keys_address
):
    settings = read_login_settings(login_service_published_keys=keys_address)
    with pytest.raises(SettingsRefusedError) as refusal:
        login_token_checker(settings, outbound)
    said = f"{refusal.value} {refusal.value.problems} {refusal.value.__cause__}"
    assert said.startswith("login_service_published_keys: ")
    assert HIDDEN not in said


def test_rule_23_an_issuer_the_checker_refuses_is_named_without_its_value(
    read_login_settings, outbound
):
    # A TOML basic string in the configuration file, where a backslash is written doubled.
    settings = read_login_settings(login_service=f"https://login.example.test/{HIDDEN}\\\\b/")
    with pytest.raises(SettingsRefusedError) as refusal:
        login_token_checker(settings, outbound)
    cause = refusal.value.__cause__
    assert cause is not None
    said = f"{refusal.value} {refusal.value.problems} {cause} {cause.args} {vars(cause)}"
    assert said.startswith("login_service: ")
    assert HIDDEN not in said


@pytest.mark.parametrize(
    "issuer",
    [
        f"https://login.example.test/{HIDDEN}/../b/",
        f"https://login.example.test/{HIDDEN}/%2e%2e/b/",
    ],
)
def test_rule_23_an_issuer_with_a_dot_segment_is_named_without_its_value(
    read_login_settings, outbound, issuer
):
    settings = read_login_settings(login_service=issuer)
    with pytest.raises(SettingsRefusedError) as refusal:
        login_token_checker(settings, outbound)
    cause = refusal.value.__cause__
    assert cause is not None
    said = f"{refusal.value} {refusal.value.problems} {cause} {cause.args} {vars(cause)}"
    assert said.startswith("login_service: ")
    assert HIDDEN not in said


def test_rule_23_a_bad_host_both_addresses_share_is_named_without_its_value(
    read_login_settings, outbound
):
    bad_host = f"{HIDDEN}_x.example.test"
    settings = read_login_settings(
        login_service=f"https://{bad_host}/a/",
        login_service_published_keys=f"https://{bad_host}/jwks/",
    )
    with pytest.raises(SettingsRefusedError) as refusal:
        login_token_checker(settings, outbound)
    cause = refusal.value.__cause__
    assert cause is not None
    said = f"{refusal.value} {refusal.value.problems} {cause} {cause.args} {vars(cause)}"
    assert said.startswith("login_service: ")
    assert HIDDEN not in said


@pytest.mark.parametrize(
    ("part", "value"),
    [
        ("issuer", f"https://login.example.test/{HIDDEN}\t/"),
        ("issuer", f"https://login.example.test/{HIDDEN}\x7f/"),
        ("keys_address", f"https://login.example.test/{HIDDEN}\n/jwks/"),
        ("keys_address", f"https://login.example.test/{HIDDEN}\r/jwks/"),
        ("issuer", f"\x01https://login.example.test/{HIDDEN}/"),
        ("issuer", f"https://login.example.test:8443/{HIDDEN}/"),
        ("issuer", f"https://login.example.test/{HIDDEN}/?"),
        ("issuer", f"https://login.example.test/{HIDDEN}/#"),
        ("issuer", f"https://login.example.test/{HIDDEN}%0a/"),
        ("keys_address", f"https://login.example.test/{HIDDEN}/jwks/?"),
        ("keys_address", f"https://login.example.test/{HIDDEN}/jwks/#"),
        ("keys_address", f"https://login.example.test/{HIDDEN}%7F/jwks/"),
        ("issuer", f"HTTPS://login.example.test/{HIDDEN}/"),
        ("keys_address", f"Https://login.example.test/{HIDDEN}/jwks/"),
        ("issuer", f"https://login.example.test:/{HIDDEN}/"),
        ("keys_address", f"https://login.example.test:/{HIDDEN}/jwks/"),
    ],
)
def test_rule_23_an_address_the_checker_refuses_is_named_without_its_value(outbound, part, value):
    parts = {"issuer": ISSUER, "keys_address": KEYS_ADDRESS, "audience": AUDIENCE, "login": LOGIN}
    with pytest.raises(CheckerRefusedError) as refusal:
        LoginTokenChecker(
            **parts | {part: value}, person=ActorKind.PERSON_AT_THE_CLIENT, outbound=outbound
        )
    said = f"{refusal.value} {refusal.value.args} {vars(refusal.value)}"
    assert refusal.value.part is Part(part.replace("_", " "))
    assert HIDDEN not in said


SECRET_HEADER = "X-Made-Up-Credential"


def _guarded_send(sent, path="/items", **given):
    arguments = {
        "query": (),
        "headers": {"User-Agent": "rule-23-tests/1"},
        "permit": lambda method, host, path: True,
        "credential": None,
        "body": None,
        "timeout": 3.0,
    } | given
    outbound = Outbound(sent.append, sleep=lambda wait: None)
    return outbound.send("POST", "api.example.test", path, **arguments)


def test_rule_23_a_second_secret_that_could_add_a_header_is_refused_without_repeating_it():
    held = SecretValue("made-up\nX-Other: value")
    sent = []
    with pytest.raises(ValueError) as refused:
        _guarded_send(sent, header_secret=HeaderSecret(SECRET_HEADER, held))
    assert "made-up" not in str(refused.value)
    assert sent == []


@pytest.mark.parametrize("in_body", ["first", "second"])
def test_rule_23_a_body_holding_either_secret_is_refused_naming_neither(held, other_held, in_body):
    value = held if in_body == "first" else other_held
    sent = []
    with pytest.raises(Refused) as refused:
        _guarded_send(
            sent,
            credential=held,
            header_secret=HeaderSecret(SECRET_HEADER, other_held),
            body=f'{{"note": "{value.reveal()}"}}'.encode(),
        )
    assert held.reveal() not in str(refused.value)
    assert other_held.reveal() not in str(refused.value)
    assert sent == []


def test_rule_23_a_permit_refusal_is_scrubbed_of_both_secrets(held, other_held):
    sent = []
    with pytest.raises(Refused) as refused:
        _guarded_send(
            sent,
            path=f"/a/{held.reveal()}/{other_held.reveal()}",
            credential=held,
            header_secret=HeaderSecret(SECRET_HEADER, other_held),
            permit=lambda method, host, path: False,
        )
    assert held.reveal() not in str(refused.value)
    assert other_held.reveal() not in str(refused.value)
    assert sent == []


# The sign-in check's part. Each marker is made when the test runs, so no test text holds it.
def _marker(kind: str) -> str:
    return f"{kind}-{secrets.token_hex(6)}"


def _sign_in_cases(login_service, nonce: str, sub: str) -> list[tuple[SecretValue, SignedIn]]:
    """Tokens the sign-in check signs in or refuses at each check, with the answer each gets."""
    claims = login_service.claims(nonce=nonce, sub=sub)
    refused = [
        login_service.token(claims | {"nonce": _marker("another-nonce")}),
        login_service.token(claims | {"nonce": [nonce]}),
        login_service.token(claims | {"sub": "  "}),
        login_service.token(claims | {"sub": [sub]}),
        login_service.token(claims | {"exp": float(claims["exp"])}),
        login_service.token(claims | {"aud": DISTINCT_AUDIENCE}),
        login_service.token(claims | {"exp": 1}),
        login_service.token(claims, kid=DISTINCT_KEY_ID),
        by_hand({"alg": DISTINCT_KEY_ID}, claims, b""),
    ]
    return [(login_service.token(claims), SignedIn.SIGNED_IN)] + [
        (token, SignedIn.REFUSED) for token in refused
    ]


def test_rule_23_no_sign_in_answer_shows_the_token_the_nonce_or_the_login(
    sign_in_checker, login_service
):
    nonce, sub = _marker("nonce"), _marker("login")
    for token, expected in _sign_in_cases(login_service, nonce, sub):
        answer = sign_in_checker.check(token, nonce=nonce)
        assert answer.answer is expected
        shown = _shown_in_answer(answer)
        for part in filter(None, [token.reveal(), *token.reveal().split(".")]):
            assert part not in shown
        for value in [nonce, sub, DISTINCT_AUDIENCE, DISTINCT_KEY_ID]:
            assert value not in shown


@pytest.mark.parametrize(
    "reply",
    [Reply(503, b""), Reply(200, b"not json"), Reply(200, b"{}"), OSError("no route")],
)
def test_rule_23_a_sign_in_that_couldnt_be_checked_shows_no_token_nonce_or_login(
    sign_in_checker, login_service, keys_sender, reply
):
    keys_sender.reply = reply
    nonce, sub = _marker("nonce"), _marker("login")
    token = login_service.token(login_service.claims(nonce=nonce, sub=sub))
    answer = sign_in_checker.check(token, nonce=nonce)
    assert answer.answer is SignedIn.COULDNT_CHECK
    shown = _shown_in_answer(answer)
    for value in [token.reveal(), nonce, sub]:
        assert value not in shown


def test_rule_23_a_sign_in_check_that_errors_shows_no_token(
    sign_in_checker, login_service, monkeypatch
):
    nonce = _marker("nonce")
    token = login_service.token(login_service.claims(nonce=nonce))

    def fails(*_args, **_kwargs):
        raise RuntimeError(f"the library failed on {token.reveal()} for {nonce}")

    monkeypatch.setattr(jwt, "decode", fails)
    answer = sign_in_checker.check(token, nonce=nonce)
    assert answer.answer is SignedIn.COULDNT_CHECK
    shown = _shown_in_answer(answer)
    assert token.reveal() not in shown and nonce not in shown


@pytest.mark.parametrize("around", [" {}", "{}\n", "{}\t", "{}\udc80"])
def test_rule_23_a_bad_given_nonce_is_named_without_its_value(
    sign_in_checker, login_service, around
):
    nonce = _marker("nonce")
    with pytest.raises(ValueError) as raised:
        sign_in_checker.check(login_service.token(), nonce=around.format(nonce))
    said = f"{raised.value} {raised.value.args} {raised.value!r} {vars(raised.value)}"
    assert "nonce" in said
    assert nonce not in said
    assert raised.value.__context__ is None and raised.value.__cause__ is None


def test_rule_23_a_sign_in_token_given_as_text_is_refused_without_repeating_it(
    sign_in_checker, login_service
):
    nonce = _marker("nonce")
    text = login_service.token(login_service.claims(nonce=nonce)).reveal()
    with pytest.raises(TypeError) as raised:
        sign_in_checker.check(text, nonce=nonce)
    assert text not in str(raised.value) and nonce not in str(raised.value)


def test_rule_23_the_sign_in_check_never_sends_the_token_or_the_nonce(
    sign_in_checker, login_service, keys_sender, outbound
):
    nonce = _marker("nonce")
    token = login_service.token(login_service.claims(nonce=nonce))
    sign_in_checker.check(token, nonce=nonce)
    assert outbound.credentials == [None]
    for method, url, headers, body in keys_sender.sent:
        sent = " ".join([method, url, *headers, *headers.values()])
        assert token.reveal() not in sent and nonce not in sent
        assert body is None


def test_rule_23_the_inventory_holds_names_and_never_a_value():
    for secret in INVENTORY:
        assert {each.name for each in fields(secret)} == {
            "name",
            "kind",
            "reached",
            "used_by",
            "destinations",
        }
        assert is_a_name(secret.name)
        assert kinds_in(repr(secret)) == []
