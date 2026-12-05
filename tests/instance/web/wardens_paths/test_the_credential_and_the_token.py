"""Change Manager's credential opens the Warden's path too (HQ decision D-131): the credential, a
change of it, and the bearer token, on `POST /closes`. The order they're checked in is
`test_rule_30.py`'s.
"""

import secrets

STORED = {"taken": "stored"}


def test_the_credential_refusal_is_logged_by_why_and_never_by_value(
    close, headers, capsys, credential_text
):
    wrong = f"made-up-wrong-credential-{secrets.token_hex(16)}"
    close(content=b"{}", sent_headers=headers(credential=wrong))
    out = capsys.readouterr().out
    [line] = [line for line in out.splitlines() if "credential refused" in line]
    assert "Warden's path credential refused" in line
    assert "why=wrong" in line
    assert "path=/closes" in line
    assert wrong not in out
    assert credential_text not in out


def test_the_old_credential_opens_the_path_during_a_change(
    close, headers, came, old_credential_text
):
    response = close(sent_headers=headers(credential=old_credential_text))
    assert (response.status_code, response.json()) == (200, STORED)


def test_the_bearer_scheme_is_read_in_any_case(close, headers, came, token, wardens_checker):
    response = close(sent_headers=headers(authorization=f"bearer {token.reveal()}"))
    assert response.json() == STORED
    assert wardens_checker.asked == [token]


def test_the_answer_is_logged_by_path_answer_and_refusal(close, came, capsys):
    close()
    close()
    lines = [line for line in capsys.readouterr().out.splitlines() if "answered" in line]
    assert len(lines) == 2
    assert all("Warden's path answered" in line and "path=/closes" in line for line in lines)
    assert "taken=stored" in lines[0]
    assert "taken=refused" in lines[1] and "refusal=CANT_CLOSE" in lines[1]
