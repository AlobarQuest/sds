"""What a takeover refuses besides what a client holds (`test_rule_18`), before any backup: an
engine SDS can't back up, and what isn't on this server alone."""

from dataclasses import replace

import pytest

from sds.checks.result import Answer
from sds.landlord.take_over_refusals import OLD_APP_LABEL, OLD_DATABASE_LABEL
from tests.landlord.take_over.conftest import APP, APPS, DATABASE, DATABASES

APPS_CONTAINER = f"{APP}-20261215T200000"


@pytest.mark.parametrize("engine", ["standalone-mysql", "standalone-redis"])
def test_an_engine_sds_cant_back_up_is_refused(taking, engine):
    taking.coolify.replies[DATABASES]["database_type"] = engine
    assert f"its engine is {engine}" in taking.refused()


@pytest.mark.parametrize("gone", [DATABASE, f"{APP}-20261215T200000"])
def test_what_isnt_on_this_server_is_refused(taking, gone):
    del taking.docker.standing[gone]
    assert "no running container on this server" in taking.refused()


def test_an_app_on_another_server_too_is_refused(taking):
    more = {"network": "coolify", "server_uuid": "serveruuid2"}
    taking.coolify.replies[f"{APPS}/destinations"].append(more)
    assert "another server too" in taking.refused()


def test_an_engine_that_cant_be_read_is_couldnt_check_and_nothing_is_backed_up(taking):
    del taking.coolify.replies[DATABASES]
    assert taking.run().answer is Answer.COULDNT_CHECK
    assert taking.objects == {}


def test_where_it_runs_that_cant_be_read_is_couldnt_check_and_nothing_is_backed_up(taking):
    del taking.coolify.replies[f"{APPS}/destinations"]
    assert taking.run().answer is Answer.COULDNT_CHECK
    assert (taking.objects, taking.docker.executed) == ({}, [])


def relabel(taking, name, labels, new_name=None):
    container = taking.docker.standing.pop(name)
    taking.docker.standing[new_name or name] = replace(container, labels=labels)


def test_containers_from_before_coolify_labelled_the_uuid_are_found(taking):
    relabel(taking, DATABASE, {OLD_DATABASE_LABEL: "7"})
    labels = {OLD_APP_LABEL: "7", "com.docker.compose.project": APP}
    relabel(taking, APPS_CONTAINER, labels, "shop-20261215T200000")
    assert taking.run().answer is Answer.PASSED


@pytest.mark.parametrize(
    "labels",
    [
        {OLD_APP_LABEL: "7", "com.docker.compose.project": f"{APP}2"},
        {OLD_APP_LABEL: "7", "com.docker.compose.project": APP, "coolify.pullRequestId": "3"},
    ],
)
def test_an_older_container_thats_anothers_or_a_previews_isnt_the_apps(taking, labels):
    relabel(taking, APPS_CONTAINER, labels, "shop-20261215T200000")
    assert "deployed again" in taking.refused()
