# Onboarding a member, and correcting its onboarding

Before a client has an instance, `sds-readiness` says what an app still needs, and drafts the member's file:
[What an app needs before it's onboarded](onboarding-readiness.md).

[Onboarding a client, step by step](onboard-a-client.md) has the whole path in order, and a command that says where
a member stands on it.

`sds-onboard` does the next step of one member's onboarding and stops, so running it again is always
safe. The Warden runs it in the instance's container, with the member's file, whose form is in
`src/sds/members_and_directives/onboarding_file.py`:

```sh
docker exec <client>-instance /app/.venv/bin/sds-onboard --settings /etc/sds/settings.toml \
  --footprint <file> --by "<the Warden's name>"
```

`<file>` is its path in the container. A host in it can have 253 characters, and 63 in each part between dots; a
longer one is refused. Its answer about the checks' secrets is explained in
[Putting SDS on a server](server-run.md).

1. The first run checks the member's readiness and proposes the onboarding. Its last line gives
   `approve_at`, the page in Change Manager where the client approves or refuses it.
2. Once the client has approved, a run creates what the file's `[creates]` names, and puts the
   onboarding in force.

The page the client approves gives the branch, port, and limits of all that's created, and what couldn't be read
for each feature, and why. What's created is what they approved: a file changed in any of those since is proposed
again, and nothing is created before the client approves that one. An onboarding proposed by a release from before
the page gave those is proposed again too, unless it creates nothing. One the client refused stays refused until
the footprint, or which resources are created, changes.

Something is created once. If a create was made and a later one wasn't, and the file's limits, port, or branch are
changed before the next run, what's made keeps those it was made with, though the client approves the new ones. A
person changes it in Coolify.

Keep each member's file: a correction starts from it.

## An onboarding that takes over an app that already runs

An onboarding proposed can say what a takeover would take of an app that already runs: its name, repository and
branch, domains, settings by name only, storage, and databases, each with whether its backup was restored in a test;
the other databases its settings point to; and the fingerprint of [the landlord's kept list](take-over.md). The page
shows it as **The app SDS would take over**. It says that approving lets SDS take the app over, that nothing has
changed yet, and that the data stays where it is. What couldn't be checked is shown as that, with why. The fingerprint
the client approves covers all of it.

It also says two things SDS doesn't do: its backups are of the databases alone, never of storage, such as uploaded
files; and approving turns no feature on: each stays as it is now until the app has been taken over.

**Approving it moves nothing.** `sds-onboard` never moves the app, changes it, or creates anything beside it. The move is
[a command of its own](take-over.md#moving-the-app), and the member is onboarded once that's done:
[the whole path](take-over.md#the-whole-path-in-order).

**Deploy and Migrations are judged now,** by the app's own checks, so that the one approval covers them: a Dockerfile that builds without BuildKit,
the running commit, health, HTTPS, the branch's rule, and a migration command. What the app lacks now stays off after
the move, until a correction. So [see what it lacks](onboarding-readiness.md) and mend it before you propose.

To propose one:

1. **Run the landlord's command** for the app and each of its databases, and copy the list it keeps:
   [how](take-over.md).
2. **Write the member's file** as for any onboarding. `[deploys]` and `databases` give the names the app and its
   databases will have on the landlord's list. `[creates]` gives the networks and `change_manager`, and no app or
   database. Add which id at the hosting each name is, for every one of them:

   ```toml
   [takes_over]
   app = "<the app's uuid>"
   databases = { <a database's name> = "<its uuid>" }
   ```

3. **Run `sds-onboard` with both files**, each at its path in the container:

   ```sh
   docker exec <client>-instance /app/.venv/bin/sds-onboard --settings /etc/sds/settings.toml \
     --footprint <file> --take-over <the landlord's list> --by "<the Warden's name>"
   ```

4. **Check each name and id on the page** at `approve_at`, and then the client answers.
5. **Once they've approved, run it again** with the same two files. It exits 5 and prints
   [the approval file](take-over.md#the-approval-file). Move the app with that, print the move, and
   [run it a last time with `--moved`](take-over.md#onboarding-the-moved-app).

A run with the same two files adds nothing. A list that changed, or a proof that did, is proposed again, and the
client approves it again. So is another id for a name. A list the client was asked about before, and that isn't the
one proposed last, isn't proposed again until something in it, or in a proof, changes.

| What the last line says, with exit 2 | What to do |
|---|---|
| `the landlord's list is refused`, and why | The file isn't as the landlord wrote it, is another client's, or holds a value SDS doesn't record, such as a blank name. Nothing is cut short. Correct it in Coolify, and run the landlord's command again |
| It isn't `a plain address`, or holds a login or a password | Take the login out of the address in Coolify, change that login, and run the landlord's command again |
| An app or a database is in one file and not in the other, or comes from another repository | Give the landlord's command and `[takes_over]` the same app and databases |
| `the file takes over an app or a database that onboarding created` | It's SDS's already. Take it out |
| `an app or a database the file takes over was taken over before, by another name or id` | Take `[takes_over]` out of the file, and run it without `--take-over` |
| `this run's files aren't the ones they approved` | Give it the files the client approved. Until the app has moved and the member is onboarded, every other run is refused, corrections included |
| `another one was proposed after it` | Go on with the takeover proposed last, not with this one |
| `the app isn't shown as moved`, or `the file of the app's move is refused` | [What each reason means](take-over.md#onboarding-the-moved-app) |

One other run goes on after the client has approved, while it's given no `--moved`: one that takes over the same app
with something changed. It's proposed in place of the one approved, which can't be moved or onboarded from then on,
even if the client refuses the new one. So don't do that once the app has moved.

Once the member is onboarded, the app and its databases are the member's. [A correction](#correcting-an-onboarding)
treats them as what onboarding created, with or without `--take-over` and `[takes_over]`; leave both out to have a new
database created. An app whose running commit can't be read then is `can't be checked now`, never proposed with Deploy
off. **The instance mustn't go back to a release from before this one** after that: the older code would propose
turning the app's features off.

A part the landlord couldn't read doesn't stop the proposal: the client sees it as that. A database whose backup
passed its test restore is ready for Backups. One whose backup failed it makes Backups failed, and one that couldn't be
checked makes it couldn't check. The page says which and why, and the others' backups still come on after the move. The
move itself refuses until each backup is proven. So once the app has moved, `sds-onboard` run again proposes Backups for
one that wasn't ready when the client approved.

## What each feature being off means

The page the client approves says, for each feature, whether it's on once they approve. A feature runs only
while it's on in the onboarding in force, and a correction is how one is turned on or off.

| Feature | While it's off for the member |
|---|---|
| Update | SDS proposes no dependency update, a known vulnerability's patch included, and reads nothing for one |
| Deploy | An approved change is merged and not deployed, and the work's done line says so. A change that needs a setting is refused before the merge |
| Migrations | A change that needs a database migrated is refused before the merge. Migrations is on only while Deploy is |
| Backups | No database of the member's is ready, so none is backed up |

- **A refusal names the feature**, and is given before the merge. Only a change merged before the feature was
  turned off is refused after it: it's on the default branch, and nothing of the app's was changed. Turn the
  feature on with a correction, or make the change without what needs it.
- **Rollback is never off.** A release SDS deployed that fails its health check goes back, though Deploy
  was turned off since.
- **A release that's under way finishes.** Turned off after a setting was set, a migration ran, or the deploy
  was asked, a feature is off from the next change on.
- **Backups goes by database.** Each database onboarding created is backed up. One that existed before isn't,
  since taking it over is the Warden's decision, unless it's in a takeover with a proven backup. The page names it as not backed up, it raises no alert, and
  it never stops the others' backup. That's so too under an onboarding approved before, which had Backups off
  for the one that wasn't ready.
- **When whether a feature is on can't be read**, nothing is done and it's couldn't check, never off.
- **A member onboarded by hand**, before the client was asked, has every feature on for what its footprint
  holds, until a correction is in force.

## An app onboarding creates

Nothing answers at a new app's addresses until its first deploy, so its running commit, health, and HTTPS
couldn't be checked, and what's missing lists the app's addresses. Those alone don't keep Deploy off: it's on
once the client approves, and the first approved change deploys the app. Something else missing, such as a
Dockerfile [that builds without BuildKit](onboarding-readiness.md#what-node-apps-most-often-lack), does keep it off.

If the app has no page at `/`, set its health check's path in Coolify before that first deploy, or the deploy
never goes live: [why](landlord-migrations.md#what-a-deploy-of-such-an-app-does).

The landlord builds the app's image, and Coolify only runs it: [how a deploy goes](landlord-migrations.md#what-a-deploy-of-such-an-app-does).

The first deploy goes ahead though the app's health couldn't be read before it. From then on, a health read
that couldn't be made holds a release back, as for any other app.

An app created before this has Deploy off, as its client approved. Run `sds-onboard` with the same file: it
proposes Deploy on.

Coolify doesn't deploy the app when its branch is pushed. Only SDS's deploy does, at the commit it merged. The
landlord creates the app that way and reads the setting back; if Coolify says otherwise, or doesn't say, the
create stays couldn't check. Turn off the app's automatic deploys in Coolify, and run `sds-onboard` again. An app
the landlord didn't create keeps the setting it has.

## Correcting an onboarding

A member's database is added, its health address moves, or something it lacked is there now. The client
approves the change the same way as the first onboarding.

1. **Change the file** to what the footprint is now. To have a new database created, name it in
   `databases` and in `[creates]`. What onboarding created
   before can stay in `[creates]`, and is never created again. When the footprint no longer names a database
   or an app, take it out of `[creates]` too, or the file is refused. For changed readiness alone, change nothing.
2. **Run `sds-onboard`.** It runs the readiness checks again, which push a branch to the member's
   repository as [the first run does](server-run.md), and proposes the change.
3. **The client approves or refuses it** at `approve_at`.
4. **Run it again with the same file.** It creates what's new, and puts the change in force. The
   approval alone doesn't, so don't leave this run out.

Until step 4 is done, the last approved onboarding stays in force, and the member stays in service on
it. That's so while the change waits, after the client refuses it, and when a create isn't done.

| Exit | What the last line says | What to do |
|---|---|---|
| 0 | `nothing changed: the onboarding the client approved stays in force` | Nothing: nothing was proposed. A change proposed before from another file still waits for its answer |
| 0 | `onboarding's entry is on the record` | Nothing: the change is in force |
| 4 | It's proposed, or waits for the client's answer | Wait for the client, and run it again |
| 2 | `the client refused the onboarding proposed last` | Change the file, or leave it. Refused readiness is proposed again once it changes |
| 2 | `this onboarding was proposed before` | See below |
| 3 | `nothing is proposed: <features> can't be checked now` | Something can't be read now, so whether a feature changed isn't known. Run it again once it can be |
| 3 | The same, for Deploy, of an app SDS deployed that's down | Run it again once the app is up |
| 3 | Another reason | Read `reason`, and run it again |

**Nothing is removed.** When the file no longer names an app, a database, or a repository that the
onboarding in force names, the line lists it in `left_the_footprint`. It still exists. Whether it goes is
the client's to say, and a person removes it.

**A member can go back to an earlier footprint,** such as a health address moved and moved back, or a feature
turned off that's ready again. It's a new proposal, since it names the onboarding in force that it replaces, and
the client approves it again.

**What a correction can't do:**

- Change the limits, the port, the branch, or the hosts of what onboarding created. The file's `[creates]`
  says nothing of what's there already. So when an app's health address moves to a new host, a person
  serves the app there first.
- Ask the client again for what's been proposed already while the same onboarding, or none, is in force. That's
  so at a first onboarding too, such as for a port changed and changed back before it's approved. A refusal is
  final for what was refused, whatever couldn't be read since, or why. The order of `commands` and of
  `databases` is part of what's approved, so either in another order is a new proposal.

Once a member is onboarded, its client sets its [directives and version limits](directives-and-limits.md) in
Change Manager.
