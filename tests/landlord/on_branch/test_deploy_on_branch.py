"""The deploy ask deploys only a commit on the branch the hosting deploys the app from, read from
the hosting and compared by GitHub on the landlord's own knowledge (D-126): one off the branch is
refused by name, and a read that fails is couldn't check. Either way nothing is deployed."""

import json

from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH, Deploy, deploy_answer_from
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.landlord.vendors import AppBranch
from tests.landlord.conftest import COMMIT, OTHER_COMMIT


def deploy(landlord, commit=COMMIT):
    status, body = landlord.ask(DEPLOY_PATH, {"resource": "a-web-app", "commit": commit})
    return status, deploy_answer_from(status, body, "a-web-app", commit)


def test_a_commit_on_the_apps_branch_is_deployed(landlord):
    status, answer = deploy(landlord)
    assert (status, answer.answer) == (202, Deploy.STARTED)
    assert landlord.hosting.branches_read == ["appuuida1"]
    assert landlord.launches.code.compared == [("made-up-owner/a-web", "main", COMMIT)]
    assert landlord.hosting.deployed == [("appuuida1", COMMIT)]


def test_a_commit_not_on_the_apps_branch_is_refused_by_name_and_nothing_is_deployed(landlord):
    landlord.launches.code.off_branch.add(OTHER_COMMIT)
    status, answer = deploy(landlord, OTHER_COMMIT)
    assert (status, answer.answer, answer.refusal) == (
        403,
        Deploy.REFUSED,
        Refusal.COMMIT_NOT_ON_BRANCH,
    )
    assert landlord.hosting.deployed == []


def test_a_branch_read_that_fails_couldnt_check_and_nothing_is_compared_or_deployed(landlord):
    landlord.hosting.branch_failing = True
    status, answer = deploy(landlord)
    assert (status, answer.answer) == (503, Deploy.COULDNT_CHECK)
    assert landlord.launches.code.compared == []
    assert landlord.hosting.deployed == []


def test_a_compare_that_fails_couldnt_check_and_nothing_is_deployed(landlord):
    landlord.launches.code.compare_failing = True
    status, answer = deploy(landlord)
    assert (status, answer.answer) == (503, Deploy.COULDNT_CHECK)
    assert landlord.hosting.deployed == []


def test_an_app_deployed_from_a_repository_not_on_the_clients_list_is_refused(landlord):
    landlord.hosting.branches["appuuida1"] = AppBranch("made-up-owner/b-web", "main")
    status, answer = deploy(landlord)
    assert (status, answer.refusal) == (403, Refusal.NOT_ON_THE_LIST)
    assert landlord.launches.code.compared == []
    assert landlord.hosting.deployed == []


def test_the_refusal_names_only_the_refusal(landlord):
    landlord.launches.code.off_branch.add(COMMIT)
    status, body = landlord.ask(DEPLOY_PATH, {"resource": "a-web-app", "commit": COMMIT})
    assert (status, json.loads(body)) == (403, {"refused": "commit_not_on_branch"})
