import uuid

import pytest

from sds.identity_and_secrets.login_settings import (
    CHANGE_MANAGER,
    LOGIN,
    LOGIN_SERVICE,
    PUBLISHED_KEYS,
    WARDENS_LOGIN,
    WARDENS_VIEW,
)
from sds.instance.held_reraise import RAISE_HELD_AGAIN_AFTER
from sds.instance.outside_settings import (
    ALERT_HUB_HOST,
    ALERT_HUB_TOKEN_SECRET,
    CHANGE_MANAGER_CONTAINER,
    CHANGE_MANAGER_CREDENTIAL_SECRET,
    CHANGE_MANAGER_HOST,
    CLIENT_NAME,
    LANDLORD_HOST,
    RECORD_CONNECT_TIME_LIMIT,
    RECORD_DATABASE,
    RECORD_HOST,
    RECORD_OWNER_ROLE,
    RECORD_PASSWORD_SECRET,
    RECORD_PORT,
    RECORD_ROLE,
    RECORD_STATEMENT_TIME_LIMIT,
)
from sds.instance.run_settings import (
    INSTANCE_NAME,
    MODEL_ATTEMPTS,
    MODEL_COST,
    MODEL_INPUT_PRICE,
    MODEL_NAME,
    MODEL_OUTPUT_PRICE,
    MODEL_SECRET,
    MODEL_TOKEN_LIMIT,
    MODEL_WAY,
    PASS_EVERY,
    READ_TIMEOUT,
)
from sds.instance.settings import SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.intake.backup_settings import BACKUP_AT, BACKUP_GRACE, HOUSE_RULE_5_OFF
from sds.intake.exposure_settings import (
    EXPOSURE_RAISED_AGAIN_EVERY,
    EXPOSURE_RAISED_AGAIN_EVERY_FOR,
    EXPOSURE_TELLS_THE_WARDEN,
    EXPOSURE_WARDEN_NOT_TOLD_FOR,
)
from sds.intake.restart_settings import (
    HOUSE_RULE_4_OFF,
    RESTART_ATTEMPTS,
    RESTART_LANE_EVERY,
    RESTART_WINDOW,
)
from sds.intake.rotation_settings import ROTATION_AGE, ROTATION_LANE_EVERY
from sds.make.launch_settings import (
    INSTALL_TIME_LIMIT,
    LAUNCH_CPU,
    LAUNCH_MEMORY,
    LAUNCH_TIME_LIMIT,
)
from sds.make.step_ask_pause import STEP_ASK_PAUSE
from sds.modules.bitwarden.settings import (
    API_SERVER,
    CLIENT_PROJECT,
    IDENTITY_SERVER,
    ORGANIZATION,
    SDS_PROJECT,
    TIME_LIMIT,
)
from sds.orchestrator.limit_settings import (
    DECIDE_REMINDER_AFTER,
    TIME_LIMIT_SETTING_OF,
    TIME_LIMIT_SETTINGS,
)
from sds.orchestrator.stages import Stage
from sds.propose.draft_tries import DRAFT_TRIES
from sds.propose.size_limit import SIZE_LIMIT
from sds.release.deploy_pause import DEPLOY_PAUSE
from sds.verify.member_checks_pause import MEMBER_CHECKS_PAUSE
from sds.watch_and_report.read_pause import READ_PAUSE
from sds.watch_and_report.wait import WAIT


@pytest.fixture
def values():
    """A made-up value for each of the instance's settings, as a file holds it. The IDs are made
    at run time."""
    return {
        SIZE_LIMIT.name: "40",
        DRAFT_TRIES.name: "3",
        WAIT.name: "600",
        # Zero, so every time limit, down to its lowest, holds its tries.
        READ_PAUSE.name: "0",
        MEMBER_CHECKS_PAUSE.name: "0",
        DEPLOY_PAUSE.name: "0",
        STEP_ASK_PAUSE.name: "0",
        RAISE_HELD_AGAIN_AFTER.name: "3600",
        LOGIN_SERVICE.name: '"https://id.example.test/application/o/sds/"',
        PUBLISHED_KEYS.name: '"https://id.example.test/application/o/sds/jwks/"',
        CHANGE_MANAGER.name: '"made-up-change-manager"',
        LOGIN.name: '"made-up-login"',
        WARDENS_VIEW.name: '"made-up-wardens-view"',
        WARDENS_LOGIN.name: '"made-up-wardens-login"',
        ORGANIZATION.name: f'"{uuid.uuid4()}"',
        SDS_PROJECT.name: f'"{uuid.uuid4()}"',
        CLIENT_PROJECT.name: f'"{uuid.uuid4()}"',
        API_SERVER.name: '"https://api.bitwarden.example.test"',
        IDENTITY_SERVER.name: '"https://identity.bitwarden.example.test"',
        TIME_LIMIT.name: "30",
        LAUNCH_CPU.name: "1000",
        LAUNCH_MEMORY.name: "2048",
        LAUNCH_TIME_LIMIT.name: "1800",
        INSTALL_TIME_LIMIT.name: "600",
        **{setting.name: "3600" for setting in TIME_LIMIT_SETTINGS},
        DECIDE_REMINDER_AFTER.name: "1800",
        INSTANCE_NAME.name: '"made-up-instance"',
        PASS_EVERY.name: "60",
        MODEL_ATTEMPTS.name: "3",
        MODEL_COST.name: "1000",
        MODEL_WAY.name: '["client_key"]',
        MODEL_NAME.name: '"claude-sonnet-5-5"',
        MODEL_INPUT_PRICE.name: "300",
        MODEL_OUTPUT_PRICE.name: "1500",
        MODEL_TOKEN_LIMIT.name: "3000000",
        MODEL_SECRET.name: f'"{uuid.uuid4()}"',
        READ_TIMEOUT.name: "10",
        HOUSE_RULE_4_OFF.name: "[]",
        RESTART_LANE_EVERY.name: "300",
        RESTART_ATTEMPTS.name: "3",
        RESTART_WINDOW.name: "3600",
        ROTATION_AGE.name: "7776000",
        ROTATION_LANE_EVERY.name: "3600",
        EXPOSURE_RAISED_AGAIN_EVERY.name: "86400",
        EXPOSURE_RAISED_AGAIN_EVERY_FOR.name: "{}",
        EXPOSURE_TELLS_THE_WARDEN.name: "true",
        EXPOSURE_WARDEN_NOT_TOLD_FOR.name: "[]",
        HOUSE_RULE_5_OFF.name: "[]",
        BACKUP_AT.name: "120",
        BACKUP_GRACE.name: "7200",
        CLIENT_NAME.name: '"client-a"',
        RECORD_HOST.name: '"localhost"',
        RECORD_PORT.name: "5432",
        RECORD_DATABASE.name: '"sds_record"',
        RECORD_ROLE.name: '"sds_running"',
        RECORD_OWNER_ROLE.name: '"sds_owner"',
        RECORD_PASSWORD_SECRET.name: f'"{uuid.uuid4()}"',
        RECORD_CONNECT_TIME_LIMIT.name: "10",
        RECORD_STATEMENT_TIME_LIMIT.name: "30",
        ALERT_HUB_HOST.name: '"alerts.example.test"',
        ALERT_HUB_TOKEN_SECRET.name: f'"{uuid.uuid4()}"',
        CHANGE_MANAGER_CREDENTIAL_SECRET.name: f'"{uuid.uuid4()}"',
        LANDLORD_HOST.name: '"landlord-a1"',
        CHANGE_MANAGER_CONTAINER.name: '"change-manager-a"',
        CHANGE_MANAGER_HOST.name: '"change-manager.example.test"',
        # Above every wait the wait's own range allows, which must be below it.
        TIME_LIMIT_SETTING_OF[Stage.WATCH_AND_REPORT].name: "172800",
    }


@pytest.fixture
def read(tmp_path, values):
    """Read the made-up values, with these changes, as the instance's configuration file. A
    change to None leaves its setting out."""

    def read_with(**changes):
        lines = values | changes
        text = "".join(f"{name} = {value}\n" for name, value in lines.items() if value is not None)
        path = tmp_path / "configuration.toml"
        path.write_text(text)
        return read_the_instances_settings(path)

    return read_with


@pytest.fixture
def refused(read):
    """The problems the made-up values, with these changes, are refused for."""

    def problems(**changes):
        with pytest.raises(SettingsRefusedError) as refusal:
            read(**changes)
        return refusal.value.problems

    return problems
