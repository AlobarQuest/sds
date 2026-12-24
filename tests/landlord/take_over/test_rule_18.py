"""Rule 18, the takeover's part: what a client already holds is never listed or backed up for
another, by the landlord's own list and records alone, and every refusal comes before any backup."""

import pytest

from sds.checks.result import Answer
from sds.landlord.created import DATABASE as A_DATABASE
from sds.landlord.created import created_record
from tests.landlord.conftest import LIST, record_table
from tests.landlord.take_over.conftest import APP, APPS, DATABASE, DATABASES


def refused(taking, **given):
    """The reason of a run that was refused, with nothing backed up, made, or kept."""
    result = taking.run(**given)
    assert result.answer is Answer.FAILED
    assert result.reason.startswith("refused, and nothing is backed up")
    assert (taking.objects, taking.docker.did, taking.docker.executed) == ({}, [], [])
    assert not (taking.state / "take-overs").exists()
    return result.reason


@pytest.mark.parametrize(
    ("given", "said"),
    [
        ({"app": "appuuidb1"}, "the app appuuidb1 is another client's"),
        ({"databases": ("dbuuidb1",)}, "the database dbuuidb1 is another client's"),
        ({"databases": ("recorduuidb1",)}, "the database recorduuidb1 is another client's"),
        ({"app": "appuuida1"}, "already on this client's list"),
        ({"databases": (DATABASE, "dbuuida1")}, "already on this client's list"),
        ({"client": "client-z"}, "doesn't name the client"),
    ],
)
def test_rule_18_what_a_client_holds_is_refused(taking, given, said):
    list_file = taking.state.parent / "clients.toml"
    list_file.write_text(LIST + record_table("client-b"))
    assert said in refused(taking, **given)


def test_rule_18_what_was_made_for_a_client_no_longer_listed_is_refused(taking):
    record = created_record("client-gone", A_DATABASE, DATABASE, 1, 1)
    taking.landlord.launches.journal.write_created("gone-database", record)
    assert "another client's" in refused(taking)


def test_rule_18_with_no_good_list_its_couldnt_check(taking):
    (taking.state.parent / "clients.toml").write_text("not a list")
    result = taking.run()
    assert result.answer is Answer.COULDNT_CHECK
    assert "who holds what" in result.reason
    assert (taking.objects, taking.docker.executed) == ({}, [])


@pytest.mark.parametrize("engine", ["standalone-mysql", "standalone-redis"])
def test_an_engine_sds_cant_back_up_is_refused(taking, engine):
    taking.coolify.replies[DATABASES]["database_type"] = engine
    assert f"its engine is {engine}" in refused(taking)


@pytest.mark.parametrize("gone", [DATABASE, f"{APP}-20261215T200000"])
def test_what_isnt_on_this_server_is_refused(taking, gone):
    del taking.docker.standing[gone]
    assert "no running container on this server" in refused(taking)


def test_an_app_on_another_server_too_is_refused(taking):
    more = {"network": "coolify", "server_uuid": "serveruuid2"}
    taking.coolify.replies[f"{APPS}/destinations"].append(more)
    assert "another server too" in refused(taking)


def test_an_engine_that_cant_be_read_is_couldnt_check_and_nothing_is_backed_up(taking):
    del taking.coolify.replies[DATABASES]
    assert taking.run().answer is Answer.COULDNT_CHECK
    assert taking.objects == {}
