Outcome: done

# The instance backs up its own record each night

## What it does

- `src/sds/instance/record_backup_lane.py`: each night, at `backup_at`, the instance asks the landlord to back up `<client>-record`. One ask id for each night. A refusal or couldn't check is asked again an hour after the ask ended.
- `src/sds/record/record_backups.py`: a good night is one `RecordBackedUp` entry: its night, the dump's time, size, and SHA-256, by the instance. No migration was needed.
- Alert `The last good backup of an instance's own record is older than a night`, on a key of its own, closed by the next good backup. A refusal and a couldn't check are each a warning that says why.
- The runner never steps the entry, and `read_the_record` leaves it out. I checked every other place that lists works: each passes over it already, since it names no member and never moved.
- The lane has a time limit of its own, 5700 seconds, and a slot apart from the six reports'. A runner asked to end doesn't wait for its ask.
- Heartbeat: under the Warden's stop, a failed or late lane still shows as failed or late. A lane that keeps finding no connection is late after its limit.
- Pages: `landlord-backups.md`, and two rows of the settings page.

## Checks

- `make check`: the whole run ended `all checks: failed: tests`, with 22,976 of 22,977 tests passed and every other check passed. The one failure was `test_the_clean_tree_is_passed`, stopped at its 600-second limit while the other parts ran beside it. Run alone it passed in 395 seconds, and it is itself a full `make check` over a copy of this tree.
- Eleven deliberate breaks of the new code, one at a time: a test caught each. I wrote most rule tests after the code, not before it; the breaks are the evidence that they guard it.
- Code review: one important finding, fixed (the record's ask and a member's could compete for the landlord's one turn). `code-standards risk`: normal.
- Not run against a real landlord or R2.

## Concerns

- A restart during a long dump can raise a couldn't check warning, since the new ask waits behind the first. The next try gets the stored backup.
- A lane whose first run after a start isn't finished is couldn't check, so no heartbeat success is sent until it ends. That was so for every lane, but this one's ask can be long.
- An earlier release can't read the new kind of entry, so going back to one after a good night makes its reads of that name couldn't check. Any new kind of entry has this.
- CLAUDE.md doesn't disagree with a rule here. No concern fell outside the Standards section.

## My calls

- All good nights are under one name for the client, so a pass reads one more name, not one for each night.
- With no good night ever, the first failed ask is a missed night at once: there's no earlier time in the record to count from. A new instance whose bucket isn't set up yet alerts.
- A missed night is worked out after the ask, so one that this run mends isn't raised.
- It counts from the night the last good backup was due, not from when a late one ran.
- The record's ask and the members' backups take turns in one slot.
- The meanings of `backup_at` and `backup_grace` now name the record too, so I changed `backup_settings.py`, outside the listed files, and the settings page.
- An existing rule 35 heartbeat test expected a failed lane to show as held. I changed it to what the handoff asks.

## Rules followed

- 5, 6: the lane isn't work through the flow (HQ's call), and its entry is the account of it.
- 9, 36: don't apply; nothing is released or rolled back.
- 11: the entry names the instance, and no other kind of actor can make one.
- 14, 15: the same code for every client; the name follows from `client_name`.
- 18: the instance asks the landlord for its own client's record alone, and holds no hosting credential.
- 19: doesn't apply; no member's app is involved.
- 21: a time limit, a safe repeat, a retry the same night, and an alert that a restart doesn't lose.
- 23: the credential goes only in the ask's header; a test looks for it in entries, logs, and alerts.
- 25: the ask names one database, and the lane deletes nothing.
- 26: the lane is given only the backup caller, not the landlord caller.
- 28: a night is one added entry; another backup for the same night is refused.
- 30: the landlord's reply is checked whole before a night counts.
- 33: no new dependency or image.
- 35: under the stop nothing is asked or raised, and the stop is read again right before the ask.

## Standards followed

- Code Brain 3: JSON log lines through the instance's `structlog`.
- Code Brain 4: each caught exception becomes couldn't check, with its reason beside it, and is raised as an alert.
- Code Brain 5: errors are named by type, never by text.
- Infra Brain 2, 591-593: no secret or token in any file.
- Infra Brain 6: no migration, and no image change.
- STANDARDS.md: no new suppression comment.
