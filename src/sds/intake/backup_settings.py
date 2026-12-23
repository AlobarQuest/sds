"""House rule 5's settings: the members it's turned off for, the backup's time of day, and the grace
past a day before a member's last good backup is raised to the Warden (rules 20, 21, and 32). The
backup of the instance's own record (`sds.instance.record_backup_lane`) has the same time and grace.

None has a default: an instance doesn't start without each (rule 20). Each range is the code's, and
a value can only narrow it (rule 32): a member named in `HOUSE_RULE_5_OFF` isn't backed up, and the
grace is at most half a day, so a missed night is raised within a day and a half. Retention is the
landlord's setting, since the landlord deletes a database's old backups (D-171).
"""

from typing import Final

from sds.instance.kinds import LONGEST_NAME, Names, WholeNumber

MINUTES_IN_A_DAY: Final = 24 * 60
HALF_A_DAY: Final = 12 * 60 * 60

HOUSE_RULE_5_OFF: Final = Names(
    name="backups_off_for",
    meaning=(
        "The client's members, by name, that house rule 5 is turned off for: their databases"
        " aren't backed up, and a missed night isn't raised."
    ),
    longest=LONGEST_NAME,
)
BACKUP_AT: Final = WholeNumber(
    name="backup_at",
    meaning=(
        "The time of day each member's backup starts, by house rule 5's lane, and the backup of the"
        " instance's own record, in minutes after midnight, UTC."
    ),
    lowest=0,
    highest=MINUTES_IN_A_DAY - 1,
    zero_allowed=True,
)
BACKUP_GRACE: Final = WholeNumber(
    name="backup_grace",
    meaning=(
        "The seconds past a day that the last good backup of a member, or of the instance's own"
        " record, may be old before it's raised to the Warden as a missed night. It covers the time"
        " a night's backup takes."
    ),
    lowest=0,
    highest=HALF_A_DAY,
    zero_allowed=True,
)

BACKUP_SETTINGS: Final = (HOUSE_RULE_5_OFF, BACKUP_AT, BACKUP_GRACE)
