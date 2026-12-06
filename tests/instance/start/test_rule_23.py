"""Rule 23 at the instance's start read: equal settings refuse together, and no problem holds a
value."""

import uuid

from sds.identity_and_secrets.login_settings import (
    CHANGE_MANAGER,
    LOGIN,
    WARDENS_LOGIN,
    WARDENS_VIEW,
)
from sds.modules.bitwarden.settings import CLIENT_PROJECT, SDS_PROJECT

VIEW_PROBLEM = f"{WARDENS_VIEW.name}: it's the same as {CHANGE_MANAGER.name}"
LOGIN_PROBLEM = f"{WARDENS_LOGIN.name}: it's the same as {LOGIN.name}"
PROJECT_PROBLEM = f"{CLIENT_PROJECT.name}: it's the same as {SDS_PROJECT.name}"


def equal_logins():
    return {
        WARDENS_VIEW.name: '"made-up-shared-audience"',
        CHANGE_MANAGER.name: '"made-up-shared-audience"',
        WARDENS_LOGIN.name: '"made-up-shared-login"',
        LOGIN.name: '"made-up-shared-login"',
    }


def equal_projects(project):
    return {SDS_PROJECT.name: f'"{project}"', CLIENT_PROJECT.name: f'"{project}"'}


def held(problems, *made_up):
    return [value for value in made_up if any(value in problem for problem in problems)]


def test_rule_23_equal_logins_refuse_naming_the_settings_and_no_value(refused):
    problems = refused(**equal_logins())
    assert problems == (VIEW_PROBLEM, LOGIN_PROBLEM)
    assert held(problems, "made-up-shared-audience", "made-up-shared-login") == []


def test_rule_23_equal_projects_refuse_naming_the_settings_and_no_value(refused):
    project = str(uuid.uuid4())
    problems = refused(**equal_projects(project))
    assert problems == (PROJECT_PROBLEM,)
    assert held(problems, project) == []


def test_rule_23_equal_logins_and_projects_give_one_refusal_in_order(refused):
    project = str(uuid.uuid4())
    problems = refused(**equal_logins(), **equal_projects(project))
    assert problems == (VIEW_PROBLEM, LOGIN_PROBLEM, PROJECT_PROBLEM)
    assert held(problems, "made-up-shared-audience", "made-up-shared-login", project) == []


def test_rule_23_one_equal_login_pair_and_equal_projects_keep_the_order(refused):
    one_pair = {WARDENS_LOGIN.name: '"made-up-shared-login"', LOGIN.name: '"made-up-shared-login"'}
    project = str(uuid.uuid4())
    problems = refused(**one_pair, **equal_projects(project))
    assert problems == (LOGIN_PROBLEM, PROJECT_PROBLEM)
    assert held(problems, "made-up-shared-login", project) == []
