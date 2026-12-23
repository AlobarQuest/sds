"""The instance's settings: one tuple of every setting its start reads, from their homes."""

import importlib
import pkgutil
from collections import Counter
from collections.abc import Mapping

import sds
from sds.change_manager.settings import CHANGE_MANAGER_SETTINGS
from sds.identity_and_secrets.login_settings import EVERY_LOGIN_SETTING
from sds.instance.alert_book import ALERT_AGAIN_AFTER
from sds.instance.credential_settings import CREDENTIAL_SETTINGS
from sds.instance.heartbeat_settings import HEARTBEAT_SETTINGS
from sds.instance.held_reraise import RAISE_HELD_AGAIN_AFTER
from sds.instance.kinds import Setting
from sds.instance.outside_settings import OUTSIDE_SETTINGS
from sds.instance.run_settings import RUN_SETTINGS
from sds.instance.the_instances_settings import THE_INSTANCES_SETTINGS
from sds.intake.backup_settings import BACKUP_SETTINGS
from sds.intake.exposure_settings import EXPOSURE_SETTINGS
from sds.intake.npm_settings import NPM_READ_EVERY
from sds.intake.restart_settings import RESTART_SETTINGS
from sds.intake.rotation_settings import ROTATION_SETTINGS
from sds.make.launch_settings import LAUNCH_SETTINGS
from sds.make.step_ask_pause import STEP_ASK_PAUSE
from sds.modules.bitwarden.settings import BITWARDEN_SETTINGS
from sds.orchestrator.limit_settings import DECIDE_REMINDER_AFTER, TIME_LIMIT_SETTINGS
from sds.propose.draft_tries import DRAFT_TRIES
from sds.propose.size_limit import SIZE_LIMIT
from sds.release.deploy_pause import DEPLOY_PAUSE
from sds.release.switch_pause import SWITCH_PAUSE
from sds.verify.member_checks_pause import MEMBER_CHECKS_PAUSE
from sds.watch_and_report.read_pause import READ_PAUSE
from sds.watch_and_report.slower_reads import SLOWER_READ_EVERY
from sds.watch_and_report.wait import WAIT

CHANGE_MANAGERS_OWN = tuple(s for s in CHANGE_MANAGER_SETTINGS if s not in EVERY_LOGIN_SETTING)


def test_good_settings_read_and_name_all_eighty_one(read):
    settings = read()
    expected = tuple(
        s.name
        for s in (
            SIZE_LIMIT,
            DRAFT_TRIES,
            WAIT,
            READ_PAUSE,
            SLOWER_READ_EVERY,
            MEMBER_CHECKS_PAUSE,
            DEPLOY_PAUSE,
            STEP_ASK_PAUSE,
            SWITCH_PAUSE,
            RAISE_HELD_AGAIN_AFTER,
            ALERT_AGAIN_AFTER,
            *HEARTBEAT_SETTINGS,
            *CREDENTIAL_SETTINGS,
            *EVERY_LOGIN_SETTING,
            *BITWARDEN_SETTINGS,
            *LAUNCH_SETTINGS,
            *TIME_LIMIT_SETTINGS,
            DECIDE_REMINDER_AFTER,
            *RUN_SETTINGS,
            *RESTART_SETTINGS,
            *BACKUP_SETTINGS,
            *ROTATION_SETTINGS,
            NPM_READ_EVERY,
            *EXPOSURE_SETTINGS,
            *OUTSIDE_SETTINGS,
        )
    )
    assert settings.names == expected
    assert len(settings.names) == 81
    assert settings.value_of(SIZE_LIMIT) == 40
    assert settings.value_of(DRAFT_TRIES) == 3
    assert settings.value_of(WAIT) == 600
    assert settings.value_of(READ_PAUSE) == 0
    assert settings.value_of(MEMBER_CHECKS_PAUSE) == 0
    assert settings.value_of(DEPLOY_PAUSE) == 0
    assert settings.value_of(STEP_ASK_PAUSE) == 0
    assert settings.value_of(RAISE_HELD_AGAIN_AFTER) == 3600


def test_the_tuple_holds_each_home_once_and_no_name_twice():
    assert THE_INSTANCES_SETTINGS == (
        SIZE_LIMIT,
        DRAFT_TRIES,
        WAIT,
        READ_PAUSE,
        SLOWER_READ_EVERY,
        MEMBER_CHECKS_PAUSE,
        DEPLOY_PAUSE,
        STEP_ASK_PAUSE,
        SWITCH_PAUSE,
        RAISE_HELD_AGAIN_AFTER,
        ALERT_AGAIN_AFTER,
        *HEARTBEAT_SETTINGS,
        *CREDENTIAL_SETTINGS,
        *EVERY_LOGIN_SETTING,
        *BITWARDEN_SETTINGS,
        *LAUNCH_SETTINGS,
        *TIME_LIMIT_SETTINGS,
        DECIDE_REMINDER_AFTER,
        *RUN_SETTINGS,
        *RESTART_SETTINGS,
        *BACKUP_SETTINGS,
        *ROTATION_SETTINGS,
        NPM_READ_EVERY,
        *EXPOSURE_SETTINGS,
        *OUTSIDE_SETTINGS,
    )
    counts = Counter(setting.name for setting in THE_INSTANCES_SETTINGS)
    assert [name for name, n in counts.items() if n > 1] == []


def test_the_tuple_holds_none_of_change_managers_own_four():
    assert len(CHANGE_MANAGERS_OWN) == 4
    assert [s for s in CHANGE_MANAGERS_OWN if s in THE_INSTANCES_SETTINGS] == []


def every_module(path, prefix):
    """The name of every module under `path`, at any depth, importing each directory's to look in
    it."""
    for found in pkgutil.iter_modules(path, prefix):
        yield found.name
        if found.ispkg:
            yield from every_module(importlib.import_module(found.name).__path__, f"{found.name}.")


def test_every_setting_declared_under_sds_is_read_at_a_start():
    declared = []
    for name in every_module(sds.__path__, "sds."):
        for value in vars(importlib.import_module(name)).values():
            # A mapping's settings are declared in it, as each stage's time limit is.
            held = value.values() if isinstance(value, Mapping) else (value,)
            declared.extend(s for s in held if isinstance(s, Setting) and s not in declared)
    read_at_a_start = (*THE_INSTANCES_SETTINGS, *CHANGE_MANAGER_SETTINGS)
    # The walk reached every home, so finding nothing more means there's nothing more.
    assert [s.name for s in read_at_a_start if s not in declared] == []
    assert [s.name for s in declared if s not in read_at_a_start] == []
