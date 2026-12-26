"""Rule 26: each login reads only its own view of the directives and version limits."""

from tests.instance.web.parts.conftest import answered, refused


def test_rule_26_the_clients_login_cant_read_the_wardens_view_nor_the_warden_the_clients(
    client, headers, token, wardens_token
):
    for path, sent in (("/warden/record/parts", token), ("/record/parts", wardens_token)):
        assert answered(client.get(path, headers=headers(sent))) == refused("LOGIN_REFUSED")
    for path, sent in (("/warden/record/parts", wardens_token), ("/record/parts", token)):
        assert client.get(path, headers=headers(sent)).status_code == 200
