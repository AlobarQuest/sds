# Directives and version limits

What a client decides in advance for each of its members, how the client sets it, and where the Warden sees it.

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

`/warden/directives`, linked from the Warden's page, shows the same facts and has no form. Both pages also show
whether the Warden's switch in the member's record turned house rule 4 or 5 off. They don't show one that the
instance's settings turn off (`restarts_off_for`, `backups_off_for`).

## When a change isn't recorded

| What the page says | What it means | What to do |
|---|---|---|
| This was changed after you opened the page | Someone changed the same directive or limit since the page was opened, so the choice was made on old facts | Look at the page again, and choose again |
| SDS couldn't be asked what's set now, so your change wasn't recorded | The instance, or that member's record, couldn't be read. Nothing was sent | Try again in a few minutes. If it goes on, see the instance's health |
| SDS couldn't tell whether your change was recorded | The change was sent, and no whole answer came back | Open the page again to see what's set now. Sending the same change again from the old page is safe: it's recorded once |
| The directives and version limits couldn't be checked | The read failed, or the instance and Change Manager are of different releases and only one has these pages. The rest of Change Manager works | Put both on the same release |
| This member's directives and version limits couldn't be checked | That member's record couldn't be read. The other members are shown | Look for `member unread` in the instance's log: it names the error's type |

## When the client's choice and the work don't agree

The newest change of each directive and limit is the one in force. Work that Decide already approved keeps its
approval, and work that already has its proposal version isn't stopped by a limit that's set later. The client
can refuse or cancel it.

Restart or backup work that was opened just before its house rule was switched off ends at Decide with nothing
needed, and its line names the rule. The client isn't asked about it, and nothing was changed.
