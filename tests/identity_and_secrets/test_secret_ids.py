"""The instance's settings' map of secret names to Bitwarden IDs, checked against the inventory."""

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import INVENTORY, Reached
from sds.identity_and_secrets.secret_ids import check_secret_ids

ID = "00000000-0000-4000-8000-000000000001"
NEEDED = {secret.name: ID for secret in INVENTORY if secret.reached is Reached.BY_NAME}


def test_a_map_with_each_name_the_store_is_asked_for_is_passed():
    checked = check_secret_ids(NEEDED)
    assert checked.answer is Answer.PASSED
    assert checked.examined == f"{len(NEEDED)} secrets the inventory needs a Bitwarden ID for"


def test_a_name_the_inventory_doesnt_list_is_failed_and_named():
    checked = check_secret_ids(NEEDED | {"made_up_extra": ID})
    assert checked.answer is Answer.FAILED
    assert checked.reason == "made_up_extra: the inventory doesn't list it"


def test_a_placed_secret_given_an_id_is_failed():
    placed = next(secret.name for secret in INVENTORY if secret.reached is Reached.PLACED)
    checked = check_secret_ids(NEEDED | {placed: ID})
    assert checked.answer is Answer.FAILED
    assert checked.reason == f"{placed}: the inventory doesn't list it"


def test_a_key_that_isnt_a_name_isnt_repeated():
    shaped = "sk-" + "a" * 24
    checked = check_secret_ids(NEEDED | {shaped: ID})
    assert checked.answer is Answer.FAILED
    assert checked.reason == "a key that isn't a secret's name"


def test_a_map_that_raises_when_read_is_couldnt_check():
    class Raises(dict):
        def items(self):
            raise OSError("made up")

    checked = check_secret_ids(Raises(NEEDED))
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason == "the settings' map of secret IDs couldn't be read: OSError"


def test_an_id_that_isnt_a_bitwarden_id_is_failed_and_its_name_given():
    name = next(iter(NEEDED))
    checked = check_secret_ids(NEEDED | {name: " made-up "})
    assert checked.answer is Answer.FAILED
    assert checked.reason == f"{name}: its Bitwarden ID isn't a UUID"
    assert "made-up" not in checked.reason
