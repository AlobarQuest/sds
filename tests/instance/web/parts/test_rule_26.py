"""Rule 26: each login reads only its own view of the directives and version limits."""

from tests.instance.web.parts.conftest import STORED, answered, refused, switched


def test_rule_26_the_clients_login_cant_read_the_wardens_view_nor_the_warden_the_clients(
    client, headers, token, wardens_token
):
    for path, sent in (("/warden/record/parts", token), ("/record/parts", wardens_token)):
        assert answered(client.get(path, headers=headers(sent))) == refused("LOGIN_REFUSED")
    for path, sent in (("/warden/record/parts", wardens_token), ("/record/parts", token)):
        assert client.get(path, headers=headers(sent)).status_code == 200


def test_rule_26_only_the_warden_is_shown_a_switchs_reason(
    client, headers, token, wardens_token, send_switch
):
    why = "zz-why-it-is-off"
    assert send_switch(switched(reason=why)) == STORED
    clients = client.get("/record/parts", headers=headers(token))
    wardens = client.get("/warden/record/parts", headers=headers(wardens_token))
    assert clients.json()["members"][0]["parts"]["house_rules_off"] == [4]
    assert why not in clients.text
    assert why in wardens.text
