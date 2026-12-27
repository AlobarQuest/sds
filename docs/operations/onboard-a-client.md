# Onboarding a client, step by step

The whole path that brings a client onto SDS, in order, for one member. Each step says who does it, what done looks
like, and the page that says how. A client's next member starts at step 3.

## Where it stands

On the server, as root, from the root of this repository:

```sh
.venv/bin/python deploy/server/onboarding_status.py <settings file> --member <name>
```

It changes nothing, so running it again is safe. As with `kit.py --check`, no run of the kit or of the put-back pass
goes on beside it: it waits for one to end, and holds them back for the few minutes it can take.

Each line is JSON: one for each step below, with who does it, its answer, and why. The last line gives the first step
in order that isn't done or couldn't be checked, who does it, and the page to read.

| `answer` | What it means |
|---|---|
| `done` | What the step's part below says is so |
| `nothing needed` | The step isn't one for this member, and `why` says why: its Update or Backups is off, or it has no database |
| `not done` | `why` says what's missing |
| `couldn't check` | Something couldn't be read. It's never taken for done, nor for not done |

| Exit | What it means |
|---|---|
| 0 | Every step is done, or needs nothing |
| 1 | A step isn't done, or the settings file is refused |
| 3 | No step is known to be undone, and one couldn't be checked; or it couldn't run at all, and `reason` says why |

It reads the server, the client's instance, and the landlord. When one of them can't be reached, the steps that rest on
it couldn't be checked, and the others are still read. The instance and the landlord have to run a release that has
this command's parts; an earlier one gives couldn't check.

## 1. The client's accounts and access

**Who:** the Warden, with the client. **How:** [What a person does](server-run.md#what-a-person-does), the part before
the first run.

**Done:** every secret the settings file names can be read, and the login service's published keys answer. Nothing here
can look at an account itself, so the line says that wasn't checked.

## 2. The instance

**Who:** the Warden. **How:** [Running it](server-run.md#running-it), and then
[clearing the Warden's stop](server-run.md#the-wardens-stop).

**Done:** all that `kit.py --check` checks passes, the instance answers that it's ready, and
the Warden's stop is clear.

## 3. The readiness report

**Who:** the Warden. **How:** [What an app needs before it's onboarded](onboarding-readiness.md), then the first run of
[`sds-onboard`](onboarding.md). For an app that already runs,
[the landlord's list and its proofs](take-over.md#running-it) come first.

**Done:** an onboarding is proposed for a member of the name you gave, which holds the report. A report by
`sds-readiness` alone isn't recorded, so this step isn't done until then.

## 4. What the app must add

**Who:** the client, in the app's repository. **How:** [Read its answer](onboarding-readiness.md#read-its-answer), and
[samples to copy](onboarding-samples.md). Run `sds-onboard` again afterwards.

**Done:** the onboarding proposed last lacks nothing. It's done too once the client has approved one that lacks
something: that feature stays off, and the line names what it lacks.

## 5. The client's approval

**Who:** the client, in Change Manager. **How:** [Onboarding a member](onboarding.md), at the page `approve_at` gives.

**Done:** the client approved the onboarding proposed last. When they refused that one, the one in force before it is
what counts. While [a correction](onboarding.md#correcting-an-onboarding) waits for their answer, this step and the
next aren't done again, though the member stays in service.

## 6. The takeover or the create

**Who:** the Warden. **How:** for an app that already runs, [Moving the app](take-over.md#moving-the-app). For a new
one, `sds-onboard` once more, which creates it: [An app onboarding creates](onboarding.md#an-app-onboarding-creates).

**Done:** the onboarding the client approved is in force. For a takeover, the landlord also says that the app is
moved, for that very approval.

## 7. The first backup and a restore of it

**Who:** SDS makes the backup, each night. The Warden restores one. **How:**
[The landlord's backups](landlord-backups.md), and then
[Proving a member's backup](restore.md#proving-a-members-backup).

**Done:** each of the member's databases that SDS backs up has a good backup on the record, and the landlord keeps a
good restore of a backup of it. For a takeover, the proof made before the move is that restore.

## 8. The first update

**Who:** SDS. It proposes an update once one is due, and the client approves it in Change Manager, unless
[a directive](directives-and-limits.md) covers it.

**Done:** SDS released a dependency update of the app, watched it, and reported on it, and the change isn't held after
a rollback.

When nothing comes: look in Change Manager for one that waits for the client,
[at whether Update is on](onboarding.md#what-each-feature-being-off-means), and
[at the instance's alerts](server-run.md#the-instances-health-and-heartbeat). An app that's up to date has no update to
make, so this step can take a while.
