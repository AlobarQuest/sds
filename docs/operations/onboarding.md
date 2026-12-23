# Onboarding a member, and correcting its onboarding

`sds-onboard` does the next step of one member's onboarding and stops, so running it again is always
safe. The Warden runs it in the instance's container, with the member's file, whose form is in
`src/sds/members_and_directives/onboarding_file.py`:

```sh
docker exec <client>-instance /app/.venv/bin/sds-onboard --settings /etc/sds/settings.toml \
  --footprint <file> --by "<the Warden's name>"
```

`<file>` is its path in the container. Its answer about the checks' secrets is explained in
[Putting SDS on a server](server-run.md).

1. The first run checks the member's readiness and proposes the onboarding. Its last line gives
   `approve_at`, the page in Change Manager where the client approves or refuses it.
2. Once the client has approved, a run creates what the file's `[creates]` names, and puts the
   onboarding in force.

Keep each member's file: a correction starts from it.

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
| 3 | Another reason | Read `reason`, and run it again |

**Nothing is removed.** When the file no longer names an app, a database, or a repository that the
onboarding in force names, the line lists it in `left_the_footprint`. It still exists. Whether it goes is
the client's to say, and a person removes it.

**What a correction can't do yet:**

- Change the limits, the port, the branch, or the hosts of what onboarding created. The file's `[creates]`
  says nothing of what's there already. So when an app's health address moves to a new host, a person
  serves the app there first.
- Put an onboarding back to exactly what was proposed before, with the same footprint and the same
  readiness: a health address moved and moved back, or a feature that was turned off and is ready again. An
  approval is for one fingerprint, and an old one never approves a new proposal. The order of `commands` and
  of `databases` is part of the fingerprint, so listing either in another order makes it a new proposal.
