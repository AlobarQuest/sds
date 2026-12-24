"""Every secret in the inventory has an answer to an exposure and to its age, so a later secret with
neither fails here."""

from collections import Counter

from sds.identity_and_secrets.inventory import (
    AGES_RAISED,
    CLIENTS_SECRETS,
    INVENTORY,
    KEPT,
    NO_AGE_HERE,
    ROTATED,
    WARDENS_SECRETS,
    Kind,
)

NAMES = Counter(each.name for each in INVENTORY)


def test_each_secret_is_rotated_or_told_of_when_its_exposed():
    assert Counter([*ROTATED, *KEPT, *CLIENTS_SECRETS, *WARDENS_SECRETS]) == NAMES


def test_each_secrets_age_is_read_or_the_reason_it_cant_be_is_written():
    # A kept copy lives only as long as its rotation, which is itself watched.
    assert Counter([*ROTATED, *AGES_RAISED, *NO_AGE_HERE]) == NAMES - Counter([*KEPT])


def test_each_kept_copy_is_of_a_secret_sds_rotates():
    assert set(KEPT.values()) <= set(ROTATED)


def test_the_clients_secrets_are_the_inventorys():
    theirs = {each.name for each in INVENTORY if each.kind is Kind.CLIENTS}

    assert set(CLIENTS_SECRETS) == theirs


def test_sds_rotates_only_what_it_makes():
    made = {each.name for each in INVENTORY if each.kind is Kind.SDS_MAKES}

    assert {*ROTATED, *KEPT} == made
