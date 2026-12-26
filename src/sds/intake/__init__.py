"""Intake.

Takes in: Everything that happened and everything someone asked. All work enters here.

Gives out:
Through the "something happened" door, a reported fact about a member, checked and stored as an
entry in the member's record, and one of three answers: stored (a fact sent again is stored again
and adds nothing), refused with its refusal by name, or couldn't check with a reason. It takes the
client's members, read whole or unread, the work's record, and the kinds of fact and of change that
SDS's code declares. A fact may hold its kind of fact and that kind's values, and then only a module
reports it. Its kind's rule gives a kind of change, none, or can't tell, before anything is stored.
A kind of change: the fact is stored and starts one work, whose first entry names the client, the
member, the fact, and the kind of change, and stored names that work; sent again, it finds the same
work. None: the fact is stored and starts no work. Can't tell: couldn't check, and nothing is
stored. It also gives out a check of whether a door meets that contract, in one of three answers.

Through the "add a request" path, the "someone asked" door: a request a person at the client typed,
about one member, with their login token, checked by the login token checker it's given, then
checked itself, then checked to be about one of the client's members, and stored as typed as the
first entry of the work named from the request's own name, naming that member. A name that starts
as a reported fact's work's names do is refused. It takes the
client's members, read whole or unread. It gives one of three answers: stored (a request sent again
is stored again and adds nothing), refused with its refusal by name, or couldn't check with a
reason. It also gives out a check of whether a path meets that contract, in one of three answers.

Its stage gives one line, done, saying the door the work came in by. Its npm reporter, given what
each npm member's lock file installs, a registry reader, and the record, reads each member as often
as `npm_settings.NPM_READ_EVERY` says, by what the member's record holds. It reports each newer
release of a direct dependency through the "something happened" door, as the kind of fact
`NPM_NEWER_VERSION`, and each known vulnerability the registry's advisory data names in one, as the
kind of fact `NPM_KNOWN_VULNERABILITY`, whose rule gives house rule 7's patch. It gives Intake's
answer for each, a known vulnerability SDS doesn't fix, such as one in a dependency the member
doesn't name itself or one with no published fix (`npm_vulnerabilities`), or couldn't check for a
read that failed. The proposal texts for the work it starts are `npm_texts.NPM_TEXTS`.

Through the "something happened" door, a secret SDS makes for itself that's due to be rotated
(`rotation`): a fact, from a module, that the secret is exposed (house rule 1) or past its rotation
age (house rule 2). Checked, it starts one work of the kind a rotation, whose first entry is the
fact itself, naming the client and no member, and no member's record holds it; a secret past its age
that already has a rotation open finds that work, and an exposed one finds only an open rotation
that's for an exposure and hasn't asked for its switch. Its lane for the exposed secrets SDS is
rotating (`exposed_rotations_lane`) gives each one's open rotation, and what that waits for. It
gives the same three answers. Its rotation lane (`rotation_lane`), given the store's reader of when
a secret last changed, the rotation age, and the Warden's stop, reports each secret past its age
through that door, and gives Intake's answer for each, none for a secret within its age, or couldn't
check for a read that failed. The rotation age and how often the lane runs are settings whose
defaults the lane declares. The stage's line for a rotation names its secret.

Its exposure door (`exposure`, rules 24 and 30) takes an exposed secret of the client's own at the
client's vendors, which SDS can't rotate, from a module: checked whole, and its client and member
checked against the client's members, it starts no rotation. It starts one exposure's notice,
which never moves through the flow, whose first entry is the fact, naming the client, the secret,
and the member it's for or none; a notice of the same secret and member that isn't marked rotated
finds that notice. Its exposure lane (`exposure_lane`) adds the instance's telling to each notice
not marked rotated, at once and then at the setting's interval, the instance's or the member's own,
and raises it to the Warden first unless the setting says the Warden isn't told
(`exposure_settings`); an alert that isn't sent keeps no telling, so the next run raises it again.
Its client ages lane (`client_ages_lane`), given the
store's reader of when each of the client's own secrets last changed, in the client's other project,
gives passed, failed for a secret at the rotation age or older, or couldn't check, for each.

Its restart lane (`restart_lane`, house rule 4), given the client's members, their footprints'
Release parts, a health reader, and the Warden's stop, reads each deployed app's health address on a
timer, and gives an app that fails every try as down, whatever else is true of its member. Unless a
deploy or a rollback of it is acting (`sds.orchestrator.under_way`), a restart of it is open or past
its limit, the Warden's stop isn't clear, or house rule 4 is turned off for the member, it reports
it through the "something happened" door too, as the kind of fact `APP_DOWN`, whose rule gives a
restart, and gives Intake's answer. It gives an app that's back once, which resolves its alert, and
nothing for one that's still up. It gives a member whose rule the Warden switched on again once,
which ends the alert that says the rule is off. It gives couldn't check once a read has failed to
check for longer than Intake's time limit, and, with no answer, an app whose restarts are past their
limit. House rule 4's settings are `restart_settings`; the proposal texts for every fact are
`fact_texts.FACT_TEXTS`.

Its backup lane (`backup_lane`, house rule 5), given the client's members, their footprints'
databases, the member's record and the record of work, and the Warden's stop, reports each member's
backup that's due, once a day at the backup's time, through the "something happened" door, as the
kind of fact `BACKUP_DUE`, whose rule gives a backup of the member's databases; a member with no
database gets a fact with no kind saying nothing was backed up and why, and no work. It starts none
while one of the member's backups is open, or once one started for the due time. It gives Intake's
answer for each, couldn't check for a read that failed, and a missed night for a member whose last
good backup is older than a day and the grace, and so is the Warden's switch that last turned the
rule on again, if there's one; a backup is due from that switch too. House rule 5's settings are
`backup_settings`.
"""
