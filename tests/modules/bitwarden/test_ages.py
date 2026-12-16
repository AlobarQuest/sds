"""When a secret last changed, at Bitwarden: the date it gives, never its value (house rule 2)."""

import dataclasses
from datetime import UTC, datetime

from bitwarden_sdk import ResponseForSecretResponse

from sds.identity_and_secrets.secret_ages import Changed, changed_at
from sds.modules.bitwarden.ages import BitwardenAges
from sds.modules.bitwarden.replies import CHANGED_FIELD

REVISED = datetime(2026, 9, 1, 12, tzinfo=UTC)


def ages(made):
    return BitwardenAges(
        made.client,
        made.organization_id,
        made.project_id,
        made.ids,
        made.source,
        "https://api.made-up.example",
        "https://identity.made-up.example",
        made.factory,
    )


def revised(made, name, at):
    secret_id = made.holds(name)
    reply = made.sdk.replies[secret_id]
    assert isinstance(reply, ResponseForSecretResponse)
    assert reply.data is not None
    made.sdk.replies[secret_id] = dataclasses.replace(
        reply, data=dataclasses.replace(reply.data, **{CHANGED_FIELD: at})
    )


def test_a_held_secret_gives_when_it_last_changed(made):
    revised(made, "database_password", REVISED)

    answer = changed_at(ages(made), made.client, "database_password")

    assert (answer.answer, answer.at) == (Changed.AT, REVISED)
    assert made.value_at("database_password") not in repr(answer)


def test_a_name_the_map_doesnt_hold_is_not_there(made):
    answer = changed_at(ages(made), made.client, "unknown_secret")

    assert answer.answer is Changed.NOT_THERE


def test_bitwardens_404_is_not_there(made):
    answer = changed_at(ages(made), made.client, "database_password")

    assert answer.answer is Changed.NOT_THERE


def test_a_date_with_no_zone_couldnt_check(made):
    revised(made, "database_password", REVISED.replace(tzinfo=None))

    answer = changed_at(ages(made), made.client, "database_password")

    assert answer.answer is Changed.COULDNT_CHECK


def test_a_secret_in_another_project_couldnt_check(made):
    secret_id = made.ids["database_password"]
    made.sdk.replies[secret_id] = made.secret(
        secret_id, made.organization_id, made.other_project_id
    )

    answer = changed_at(ages(made), made.client, "database_password")

    assert answer.answer is Changed.COULDNT_CHECK
