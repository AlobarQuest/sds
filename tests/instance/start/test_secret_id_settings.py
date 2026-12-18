"""The secret ID settings: each secret the store reads by name, paired with its ID's setting."""

import pytest

from sds.identity_and_secrets.inventory import RECORD_PASSWORD
from sds.instance.outside_settings import RECORD_PASSWORD_SECRET
from sds.instance.secret_id_settings import secret_ids_of


def test_a_name_gives_the_id_its_setting_holds(read):
    settings = read()
    ids = secret_ids_of(settings, (RECORD_PASSWORD,))
    assert ids == {RECORD_PASSWORD: settings.value_of(RECORD_PASSWORD_SECRET)}


def test_a_name_no_setting_pairs_raises_key_error(read):
    with pytest.raises(KeyError):
        secret_ids_of(read(), ("a-secret-no-setting-names",))
