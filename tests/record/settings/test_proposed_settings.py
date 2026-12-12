"""The record keeps a proposal version's settings and gives them back as they were added."""

from sds.identity_and_secrets.values import fingerprint_of
from sds.propose.proposal_version import encoding_of, fingerprint
from tests.record.settings.conftest import WITH_SETTINGS, proposed_of


def test_a_version_with_settings_comes_back_equal(either, work):
    entry = proposed_of(work)
    either.add(entry)
    [read] = either.entries(work)
    assert read == entry
    assert read.version.settings == WITH_SETTINGS.settings
    assert fingerprint(read.version) == fingerprint(WITH_SETTINGS)


def test_the_settings_body_on_postgresql_gives_the_same_fingerprint(database, record, work):
    record.add(proposed_of(work))
    [(_, body)] = database.rows(work, "name, body")
    assert body["settings"] == WITH_SETTINGS.content()["settings"]
    assert fingerprint_of(encoding_of(body)) == fingerprint(WITH_SETTINGS)
