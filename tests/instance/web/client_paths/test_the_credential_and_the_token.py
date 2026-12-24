"""Change Manager's credential is checked first, then the bearer token is looked for, then the body.

A credential that doesn't open the paths gets 403 before the token or the body is looked at: the
body is never read, however malformed or large it is, and the login checker is never asked. A
missing or non-bearer `Authorization` is refused as the login's, and the body isn't read.
"""

import secrets

import pytest

from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.values import SecretValue, fingerprint_of
from sds.intake.keeping import REQUEST_TEXT_BYTES

PATHS = ["/answers", "/requests", "/cancels"]
# Far over anything either path keeps.
OVERSIZED = b"{" + b" " * (8 * REQUEST_TEXT_BYTES)
BODIES = {"not JSON": b"not json at all", "oversized": OVERSIZED}


@pytest.fixture(params=["missing", "blank", "space around", "wrong"])
def bad_credential(request):
    return {
        "missing": None,
        "blank": "",
        "space around": " made-up-credential ",
        "wrong": f"made-up-wrong-credential-{secrets.token_hex(16)}",
    }[request.param]


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("content", BODIES.values(), ids=BODIES.keys())
def test_a_credential_that_doesnt_open_gets_403_before_the_token_or_the_body(
    post, headers, watched, checker, body, bad_credential, path, content
):
    response = post(path, content=content, sent_headers=headers(credential=bad_credential))
    assert response.status_code == 403
    assert body(response)["code"] == "http_403"
    assert watched.reads == 0
    assert checker.asked == []


@pytest.mark.parametrize("path", PATHS)
def test_two_credential_headers_get_403(client, headers, credential_text, watched, path):
    sent = [(name, value) for name, value in headers().items()]
    sent.append(("X-Change-Manager-Credential", credential_text))
    response = client.post(path, content=b"{}", headers=sent)
    assert response.status_code == 403
    assert watched.reads == 0


@pytest.mark.parametrize("path", PATHS)
def test_the_credential_refusal_is_logged_by_why_and_never_by_value(
    post, headers, capsys, credential_text, path
):
    wrong = f"made-up-wrong-credential-{secrets.token_hex(16)}"
    post(path, content=b"{}", sent_headers=headers(credential=wrong))
    out = capsys.readouterr().out
    [line] = [line for line in out.splitlines() if "credential refused" in line]
    assert "why=wrong" in line
    assert f"path={path}" in line
    assert wrong not in out
    assert credential_text not in out


@pytest.mark.parametrize("path", PATHS)
def test_the_old_credential_opens_the_paths_during_a_change(
    post, headers, old_credential_text, path
):
    response = post(path, content=b"{}", sent_headers=headers(credential=old_credential_text))
    assert response.status_code == 400
    assert response.json()["taken"] == "refused"


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize(
    "authorization",
    [None, "", "Bearer", "Bearer ", "Bearer  two-spaces", "Basic bWFkZS11cA==", "made-up-token"],
)
@pytest.mark.parametrize("content", BODIES.values(), ids=BODIES.keys())
def test_a_missing_or_non_bearer_authorization_is_refused_as_the_login_before_the_body(
    post, headers, watched, checker, path, authorization, content
):
    response = post(path, content=content, sent_headers=headers(authorization=authorization))
    assert response.status_code == 400
    assert response.json() == {"taken": "refused", "refusal": "LOGIN_REFUSED"}
    assert watched.reads == 0
    assert checker.asked == []


@pytest.mark.parametrize("path", PATHS)
def test_two_authorization_headers_are_refused_as_the_login(client, headers, token, watched, path):
    sent = [(name, value) for name, value in headers().items()]
    sent.append(("Authorization", f"Bearer {token.reveal()}"))
    response = client.post(path, content=b"{}", headers=sent)
    assert response.json() == {"taken": "refused", "refusal": "LOGIN_REFUSED"}
    assert watched.reads == 0


@pytest.mark.parametrize("path", PATHS)
def test_the_bearer_scheme_is_read_in_any_case(post, headers, token, checker, path):
    post(path, content=b"{}", sent_headers=headers(authorization=f"bearer {token.reveal()}"))
    assert checker.asked == [token]


@pytest.mark.parametrize("path", PATHS)
def test_the_path_checks_the_token_once_and_before_the_body(post, checker, token, path):
    response = post(path, content=b"not json")
    assert response.json()["refusal"] in {"NOT_AN_ANSWER", "NOT_A_REQUEST"}
    assert checker.asked == [token]


# The check itself.


def made_up():
    return SecretValue(f"made-up-credential-{secrets.token_hex(16)}")


def test_the_check_opens_for_a_listed_credential_and_no_other():
    new, old, other = made_up(), made_up(), made_up()
    check = ChangeManagerCredential([new.fingerprint, old.fingerprint])
    assert check.opens(new) is True
    assert check.opens(old) is True
    assert check.opens(other) is False


@pytest.mark.parametrize("presented", [None, "", "a plain text", b"bytes", 7])
def test_the_check_opens_for_nothing_but_a_secrets_value(presented):
    check = ChangeManagerCredential([fingerprint_of("made-up-credential")])
    assert check.opens(presented) is False
    # Even the listed credential's own text, if it isn't a secret's value.
    assert check.opens("made-up-credential") is False


@pytest.mark.parametrize(
    "listed",
    [
        [],
        ["sha256:" + "0" * 64],
        [fingerprint_of("a"), fingerprint_of("a")],
        [fingerprint_of("a"), fingerprint_of("b"), fingerprint_of("c")],
    ],
    ids=["none", "not a fingerprint", "twice", "three"],
)
def test_the_check_takes_one_fingerprint_or_an_old_and_a_new_one(listed):
    with pytest.raises(ValueError):
        ChangeManagerCredential(listed)


def test_the_check_names_no_actor():
    check = ChangeManagerCredential([fingerprint_of("made-up-credential")])
    assert [name for name in dir(check) if not name.startswith("_")] == ["opens", "relist"]
