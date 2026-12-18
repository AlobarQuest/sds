"""Each secret the store reads by name, paired with the setting that gives its Bitwarden ID, and the
start's check of those IDs against the secret inventory (rule 20; build quality 1).

`check_the_secret_ids` runs with the instance's other cross-setting checks. It gives the
inventory's check (`sds.identity_and_secrets.secret_ids`) each secret's name with the ID its setting
gives, and refuses the start unless that check passed: a secret the inventory says the store reads
by name that no setting here gives an ID for, or a setting here for a secret the inventory doesn't
list, is named. The IDs of the secrets SDS makes for itself are settings too, as the record's
password's (`record_password`) must be: the instance reads it before it can read its record.

`secret_ids_of` raises `KeyError` for a name that no setting here pairs with a secret: a caller asks
only for the inventory's names.
"""

from collections.abc import Mapping
from typing import Final

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import (
    ALERT_HUB_TOKEN,
    CHANGE_MANAGER_CREDENTIAL,
    MODEL_SECRET,
    RECORD_PASSWORD,
)
from sds.identity_and_secrets.secret_ids import check_secret_ids
from sds.instance import run_settings
from sds.instance.kinds import BitwardenId
from sds.instance.outside_settings import (
    ALERT_HUB_TOKEN_SECRET,
    CHANGE_MANAGER_CREDENTIAL_SECRET,
    RECORD_PASSWORD_SECRET,
)
from sds.instance.settings import Settings, SettingsRefusedError

SECRET_ID_SETTINGS: Final[Mapping[str, BitwardenId]] = {
    RECORD_PASSWORD: RECORD_PASSWORD_SECRET,
    ALERT_HUB_TOKEN: ALERT_HUB_TOKEN_SECRET,
    CHANGE_MANAGER_CREDENTIAL: CHANGE_MANAGER_CREDENTIAL_SECRET,
    MODEL_SECRET: run_settings.MODEL_SECRET,
}


def secret_ids_of(settings: Settings, names: tuple[str, ...]) -> dict[str, str]:
    """The Bitwarden ID the settings give for each secret `names` names."""
    return {name: settings.value_of(SECRET_ID_SETTINGS[name]) for name in names}


def check_the_secret_ids(settings: Settings) -> None:
    """Refuse the settings unless the inventory's check of their secret IDs passed."""
    checked = check_secret_ids(secret_ids_of(settings, tuple(SECRET_ID_SETTINGS)))
    if checked.answer is not Answer.PASSED:
        raise SettingsRefusedError((str(checked),))
