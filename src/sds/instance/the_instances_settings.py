"""The instance's settings, read and checked together at its start (rules 20 and 32).

`THE_INSTANCES_SETTINGS` is every setting the instance's start reads, each imported from its home:
the size limit, the draft's tries, Watch and report's wait, the pause before each running-commit
read, how often a read waiting past Watch and report's time limit is made, the pause before each try
of Verify's member's checks read, the pause before each later try of Release's deploy ask, the pause
before each later ask of a step still running at Make, the pause before each later try of a
rotation's switch, how long a held change waits before it's raised again, how long before an open
condition's alert is sent again, the heartbeat's four, the two of the lane that puts Change
Manager's credential back, the six login settings, the Bitwarden adapter's six, Make's four launch
settings, each stage's time limit, the reminder at Decide, the runner's eleven, house rule 4's four,
house rule 5's three, house rule 2's two, how often the npm reporter reads, an exposed credential's
four, and the fifteen that say where the record, alert-hub, the landlord, and Change Manager are,
and how long the record may take. Change Manager's own settings aren't in it; Change Manager reads
them with its own reader.

`read_the_instances_settings` refuses a bad setting as `read_settings` does, naming it. Only when
every setting reads does it run the fourteen cross-setting checks, all of them, and raise one
refusal holding every problem from each: the logins' problems first, then the projects', then
Bitwarden's servers', then the install's time limit not below the launch's, then Watch and report's
wait not below its time limit, then the running-commit read's tries not below Release's or Watch and
report's time limit, then the member's checks read's tries not below Verify's time limit, then the
deploy's later tries with the running-commit read's not below Release's time limit, then the pauses
of Make's later asks of a step still running not below Make's time limit or the launch's, then the
reminder at Decide not below Decide's time limit, then the hosts of alert-hub, the landlord, and
Change Manager, then Change Manager's container, then a model way that picks more than one, then the
secret IDs checked against the secret inventory (`sds.instance.secret_id_settings`). No problem
holds a value. Nothing here imports Change Manager, and Change Manager imports nothing here.
"""

from pathlib import Path
from typing import Final

from sds.identity_and_secrets.login_settings import EVERY_LOGIN_SETTING, check_the_logins_differ
from sds.instance.alert_book import ALERT_AGAIN_AFTER
from sds.instance.credential_settings import CREDENTIAL_SETTINGS
from sds.instance.declarations import Declarations
from sds.instance.heartbeat_settings import HEARTBEAT_SETTINGS
from sds.instance.held_reraise import RAISE_HELD_AGAIN_AFTER
from sds.instance.outside_settings import (
    OUTSIDE_SETTINGS,
    check_the_container,
    check_the_hosts,
)
from sds.instance.run_settings import RUN_SETTINGS, check_one_model_way
from sds.instance.secret_id_settings import check_the_secret_ids
from sds.instance.settings import Settings, SettingsRefusedError, read_settings
from sds.intake.backup_settings import BACKUP_SETTINGS
from sds.intake.exposure_settings import EXPOSURE_SETTINGS
from sds.intake.npm_settings import NPM_READ_EVERY
from sds.intake.restart_settings import RESTART_SETTINGS
from sds.intake.rotation_settings import ROTATION_SETTINGS
from sds.make.launch_settings import LAUNCH_SETTINGS, check_the_install_is_below_the_launch
from sds.make.step_ask_pause import STEP_ASK_PAUSE, check_the_step_ask_pause_fits
from sds.modules.bitwarden.settings import (
    BITWARDEN_SETTINGS,
    check_the_projects_differ,
    check_the_servers,
)
from sds.orchestrator.limit_settings import (
    DECIDE_REMINDER_AFTER,
    TIME_LIMIT_SETTINGS,
    check_the_reminder_is_below_decides_limit,
    check_the_wait_is_below_watch_and_reports_limit,
)
from sds.propose.draft_tries import DRAFT_TRIES
from sds.propose.size_limit import SIZE_LIMIT
from sds.release.deploy_pause import DEPLOY_PAUSE, check_the_deploy_pause_fits
from sds.release.switch_pause import SWITCH_PAUSE
from sds.verify.member_checks_pause import MEMBER_CHECKS_PAUSE, check_the_member_checks_pause_fits
from sds.watch_and_report.read_pause import READ_PAUSE, check_the_read_pause_fits
from sds.watch_and_report.slower_reads import SLOWER_READ_EVERY
from sds.watch_and_report.wait import WAIT

THE_INSTANCES_SETTINGS: Final = (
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

# Each check that compares settings with each other, in the order its problems are given.
_CROSS_SETTING_CHECKS: Final = (
    check_the_logins_differ,
    check_the_projects_differ,
    check_the_servers,
    check_the_install_is_below_the_launch,
    check_the_wait_is_below_watch_and_reports_limit,
    check_the_read_pause_fits,
    check_the_member_checks_pause_fits,
    check_the_deploy_pause_fits,
    check_the_step_ask_pause_fits,
    check_the_reminder_is_below_decides_limit,
    check_the_hosts,
    check_the_container,
    check_one_model_way,
    check_the_secret_ids,
)


def read_the_instances_settings(path: Path) -> Settings:
    """Every one of the instance's settings in the configuration file at `path`, checked alone and
    together, or a `SettingsRefusedError` naming each bad one."""
    settings = read_settings(path, Declarations(THE_INSTANCES_SETTINGS))
    problems: list[str] = []
    for check in _CROSS_SETTING_CHECKS:
        try:
            check(settings)
        except SettingsRefusedError as refusal:
            problems.extend(refusal.problems)
    if problems:
        raise SettingsRefusedError(tuple(problems))
    return settings
