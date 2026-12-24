"""A list the landlord makes fits the part of an onboarding proposed that the client approves
(`sds.members_and_directives.take_over_proposed`). No area imports the landlord's code, so the two
shapes are stated apart, and this holds that they agree."""

import json

import pytest

from sds.checks.result import Answer
from sds.members_and_directives.take_over_proposed import Unchecked, take_over_content
from sds.record.take_over_body import take_over_of
from tests.landlord.take_over.conftest import APP, APPS, DATABASE, SECRET


def as_proposed(kept):
    """The part, from what the landlord keeps: its list, its proofs, and the list's fingerprint."""
    listed = kept["list"]
    backups = {each["database"]: each for each in kept["proofs"]}
    hosts = listed.get("other_database_hosts", {})
    unread = "settings_whose_host_couldnt_be_checked"
    return {
        **{part: listed[part] for part in ("app", "source", "domains", "settings", "storage")},
        "other_database_hosts": [
            {"host": host, "settings": names} for host, names in hosts.items()
        ],
        unread: listed.get(unread, []),
        "databases": [
            {
                **{part: each[part] for part in ("uuid", "engine", "version")},
                "backup": {part: backups[each["uuid"]][part] for part in ("answer", "reason")},
            }
            for each in listed["databases"]
        ],
        "list_fingerprint": kept["fingerprint"],
    }


def test_a_list_read_whole_fits_what_the_client_approves(taking):
    assert taking.run().answer is Answer.PASSED
    given = as_proposed(taking.kept())
    read = take_over_of(given)
    assert take_over_content(read) == given
    assert (read.app.uuid, [each.uuid for each in read.databases]) == (APP, [DATABASE])
    assert read.databases[0].backup.answer is Answer.PASSED
    assert SECRET not in json.dumps(given)


@pytest.mark.parametrize("missing", ["", "/envs", "/storages"])
def test_a_list_with_parts_that_couldnt_be_read_fits_too(taking, missing):
    """`missing` is what Coolify doesn't give: the app's own page, its settings, or its storage."""
    del taking.coolify.replies[f"{APPS}{missing}"]
    assert taking.run().answer is Answer.COULDNT_CHECK
    given = as_proposed(taking.kept())
    read = take_over_of(given)
    assert take_over_content(read) == given
    unchecked = {
        "": (read.app.name, read.source, read.domains),
        "/envs": (read.settings,),
        "/storages": (read.storage,),
    }[missing]
    assert all(type(each) is Unchecked for each in unchecked)


def test_a_database_that_couldnt_be_read_fits_too(taking):
    taking.docker.failing = {"pinned_image"}
    assert taking.run().answer is Answer.COULDNT_CHECK
    given = as_proposed(taking.kept())
    [database] = take_over_of(given).databases
    assert type(database.version) is Unchecked
    assert database.backup.answer is Answer.COULDNT_CHECK
