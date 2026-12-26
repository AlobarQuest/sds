# Directives, version limits, and house rules 4 and 5

What a client decides in advance for each of its members, how the client sets it, and where the Warden sees it. Then
how the Warden switches house rule 4 or 5 off, or on again, for one member.

- **A directive** approves a kind of change in advance. While it's on for a member, Decide approves each new work of
  that kind without asking the client. The one on offer is dependency updates within a major version
  (`DIRECTIVES_ON_OFFER` in `src/sds/members_and_directives/kinds_of_change.py`). Work the client asks for always
  waits for the client's own answer.
- **A version limit** keeps one dependency of a member below a version. Propose ends a routine update that would
  reach that version or a later one. A security patch still applies past it (house rule 7), and the client is told.

Only the client sets, changes, or removes either (rule 7). No command, setting, or page of the Warden's does.

## How the client sets one

1. The client signs in to Change Manager and opens **Directives and version limits** from the home page
   (`/directives`). It has a section for each onboarded member.
2. A directive has a button that turns it on or off. A version limit has a box for the version, which is three
   numbers, such as `6.0.0`, and a button that removes it. The last form of a member's section sets a limit for
   another dependency, by its name in npm.
3. The page opens again with what's now in force.

Each change is a new entry in the member's record that names the person, and takes effect for the next work that
reaches Decide or Propose. Turning a directive off doesn't undo an approval it already gave: the client can cancel
that work until its release starts. A directive that's no longer on offer can be turned off, and not on again.

## How the Warden sees them

`/warden/directives`, linked from the Warden's page, shows the same directives and version limits, with no form that
changes one.

## How the Warden switches house rule 4 or 5

House rule 4 restarts a member's app that's down by accident, and house rule 5 backs a member up at least nightly.
Only the Warden switches either (rule 8), and no other house rule can be switched.

1. Sign in to Change Manager as the Warden, and open **Directives and version limits** (`/warden/directives`). Each
   member's section shows the two rules: whether each is on, how many times it was switched, and the last switch's time
   and reason.
2. Write the reason, up to 2,000 bytes, and press **Switch it off** or **Switch it on**. The reason is kept in the
   member's record for good, so never write a secret or a client's private data in it.
3. The page opens again with what's now in force.

The client's page says that a rule is off, and never shows the reason. Tell the client why yourself.

| Rule | Switched off | Switched on again |
|---|---|---|
| 4 | SDS no longer restarts the app. It still reports it down, and an alert raised from then on says the rule is off. One already open keeps its text until the app is back | An app that's down is restarted on the lane's next run, and its alert no longer says that the rule is off |
| 5 | SDS makes no nightly backup, and raises no missed one | A backup starts on the lane's next run, also on a day that already had one. A missed one is counted from the later of the last good backup and the switch, so none is raised for the time it was off |

A setting of the instance can also keep a rule off for a member (`restarts_off_for`, `backups_off_for`). Either one is
enough, and the switch never overrides or changes the setting (rule 32). Neither page shows the setting: a rule that says
On and does nothing may be off by it.

## When a change isn't recorded

| What the page says | What it means | What to do |
|---|---|---|
| This was changed after you opened the page, or this house rule was switched after you opened the page | Someone changed the same directive, limit, or house rule since the page was opened, so the choice was made on old facts | Look at the page again, and choose again |
| This house rule is already switched that way | The rule was already in that state for the member | Nothing |
| SDS couldn't tell whether your change, or the switch, was recorded | The instance couldn't be asked, or no whole answer came back. The change may have been recorded, also by an earlier send of the same form | Open the page again to see what's in force now. Sending the same form again from the old page is safe: it's recorded once. If it goes on, see the instance's health |
| Your sign-in has ended, and nothing was recorded this time | The session or the login token ended, so this send was refused. An earlier send of the same form may have been recorded | Sign in again, and see what's in force before you choose again |
| The directives, version limits, and house rules couldn't be checked | The read failed, or the instance and Change Manager are of different releases and only one has these pages. The rest of Change Manager works | Put both on the same release |
| This member's directives, version limits, and house rules couldn't be checked | That member's record couldn't be read. The other members are shown | Look for `member unread` in the instance's log: it names the error's type |

## When the client's choice and the work don't agree

The newest change of each directive and limit is the one in force. Work that Decide already approved keeps its
approval, and work that already has its proposal version isn't stopped by a limit that's set later. The client
can refuse or cancel it.

Restart or backup work that was opened just before its house rule was switched off ends at Decide with nothing
needed, and its line names the rule. The client isn't asked about it, and nothing was changed.
