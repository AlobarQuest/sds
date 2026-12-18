"""The client's own secrets' ages are read in the client's other project, which the instance's token
only reads, by the IDs the settings give, and never in SDS's own project for the client."""

from sds.identity_and_secrets.inventory import MODEL_SECRET
from sds.identity_and_secrets.secret_ages import Changed, changed_at
from sds.instance.instance_secrets import client_ages_for
from sds.instance.run_settings import MODEL_SECRET as MODEL_SECRET_ID
from sds.modules.bitwarden.settings import SDS_PROJECT
from tests.fakes.bitwarden.conftest import secret


def test_a_secret_in_the_clients_other_project_gives_when_it_changed(settings, bitwarden):
    ages = client_ages_for(settings, bitwarden.token, sdk=bitwarden.factory)

    answer = changed_at(ages, ages.client, MODEL_SECRET)

    assert answer.answer is Changed.AT
    assert bitwarden.reads() == [settings.value_of(MODEL_SECRET_ID)]


def test_a_secret_held_in_sds_own_project_couldnt_check(settings, bitwarden):
    secret_id = settings.value_of(MODEL_SECRET_ID)
    bitwarden.sdk.replies[secret_id] = secret(
        secret_id, bitwarden.organization, settings.value_of(SDS_PROJECT)
    )
    ages = client_ages_for(settings, bitwarden.token, sdk=bitwarden.factory)

    assert changed_at(ages, ages.client, MODEL_SECRET).answer is Changed.COULDNT_CHECK
