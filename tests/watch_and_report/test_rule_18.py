"""Rule 18: no instance holds the full hosting credential; the landlord holds it. Watch and
report's deploy of the revert goes only through the secret store module, whose landlord caller
makes the ask, and the ask holds only the landlord's name for the app and the revert commit."""

import json

import pytest

from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, RevertLiveError
from tests.watch_and_report.conftest import (
    COMMIT,
    DEPLOYS,
    FAILED,
    PASSED,
    REVERT_COMMIT,
    AtWatch,
    called,
    deploy_due,
    station,
)


def test_rule_18_the_reverts_deploy_goes_only_to_the_secret_store_module():
    call = called(deploy_due().run())

    assert call.module == SECRET_STORE
    assert set(json.loads(call.ask)) == deploy_call.ASK_KEYS
    assert deploy_call.asked(call.ask) == (DEPLOYS.app, REVERT_COMMIT)


def test_rule_18_on_the_way_to_the_revert_live_the_one_deploy_is_the_secret_store_modules():
    at = AtWatch(deployed=True, part=DEPLOYS, before=PASSED)
    answering = station(healths=[FAILED], reads=[COMMIT, REVERT_COMMIT])
    calls = []

    def recording(call):
        calls.append(call)
        return answering(call)

    with pytest.raises(RevertLiveError):
        at.answer(recording)

    acting = [call for call in calls if call.may_act_on and call.module != GITHUB]
    assert [(call.module, call.name) for call in acting] == [(SECRET_STORE, REVERT_DEPLOY)]
