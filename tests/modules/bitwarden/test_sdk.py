"""The real SDK's settings: only the two addresses, which the SDK's own defaults don't replace."""

import uuid

from bitwarden_sdk import BitwardenClient

from sds.modules.bitwarden.sdk import real_sdk, settings_for


def test_the_settings_hold_only_the_two_addresses():
    settings = settings_for("https://api.made-up.example", "https://identity.made-up.example")
    assert settings.to_dict() == {
        "apiUrl": "https://api.made-up.example",
        "identityUrl": "https://identity.made-up.example",
    }


def test_the_real_sdk_sends_an_update_with_its_key_note_and_project(monkeypatch):
    sent = []

    def run_command(_client, command):
        sent.append(command.to_dict())
        return {"success": True, "data": None}

    monkeypatch.setattr(BitwardenClient, "_run_command", run_command)
    organization_id, secret_id, project_id = (str(uuid.uuid4()) for _ in range(3))
    value = f"made-up-value-{uuid.uuid4().hex}"
    sdk = real_sdk("https://api.made-up.example", "https://identity.made-up.example")
    sdk.update(organization_id, secret_id, "made_up_key", value, "a note", [uuid.UUID(project_id)])
    assert sent == [
        {
            "secrets": {
                "update": {
                    "id": secret_id,
                    "key": "made_up_key",
                    "note": "a note",
                    "organizationId": organization_id,
                    "value": value,
                    "projectIds": [project_id],
                }
            }
        }
    ]


def test_the_real_sdk_sends_a_create_in_one_project_a_list_and_a_delete_of_one_id(monkeypatch):
    sent = []

    def run_command(_client, command):
        sent.append(command.to_dict())
        return {"success": True, "data": None}

    monkeypatch.setattr(BitwardenClient, "_run_command", run_command)
    organization_id, secret_id, project_id = (str(uuid.uuid4()) for _ in range(3))
    value = f"made-up-value-{uuid.uuid4().hex}"
    sdk = real_sdk("https://api.made-up.example", "https://identity.made-up.example")
    sdk.create(organization_id, "made_up_key", value, "", [uuid.UUID(project_id)])
    sdk.list_secrets(organization_id)
    sdk.delete([secret_id])
    assert sent == [
        {
            "secrets": {
                "create": {
                    "key": "made_up_key",
                    "note": "",
                    "organizationId": organization_id,
                    "value": value,
                    "projectIds": [project_id],
                }
            }
        },
        {"secrets": {"list": {"organizationId": organization_id}}},
        {"secrets": {"delete": {"ids": [secret_id]}}},
    ]
