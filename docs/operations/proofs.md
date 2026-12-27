# Proving a server handles failures

These tests show that SDS on a server finds a failure, tells the Warden, and recovers. Each one breaks
something on purpose, so run them with a test client, whose work can stop, and never with a client's own.
Set the server up first, with [Putting SDS on a server](server-run.md), and let one update pass every
stage.

Keep each result with its times and what showed it. A result with no evidence hasn't passed. A test that
couldn't run is couldn't check, never passed.

Before you start:

- Copy the server's settings file, and put it back when you're done. A few tests need a shorter time.
- Leave the kit alone between breaking something and looking at it. `kit.py` repairs what it finds, and
  `kit.py --check` only looks.
- Check that the instance and the landlord each say `"heartbeat": "set up"`. With no heartbeat, silence
  raises nothing.

## The tests

| Test | What you do | What has to happen |
|---|---|---|
| A failed release goes back | [Release a version that's unhealthy](#release-a-version-thats-unhealthy) | The app runs the earlier commit and is healthy, the work is held, and the default branch gets a revert |
| An interrupted rotation finishes | [Interrupt a rotation](#interrupt-a-rotation) | The new value is in use, the old one is refused, and both temporary secrets are deleted |
| The network limits hold | [Try the addresses a client can't reach](#try-the-addresses-a-client-cant-reach) | Each connection gets no answer |
| The record can be restored | Follow [Restoring a record](restore.md), into a separate, empty database | The restore passes, and each row it holds is in the live record |
| Silence raises an alert | Stop the instance's container, then the landlord's | Each heartbeat's own alert, within its period and grace |
| The Warden's stop ends all acting | [Set the stop, then take the app down](#set-the-stop-then-take-the-app-down) | An alert, and nothing else until the stop is cleared |
| A reboot needs no person | [Reboot the server](#reboot-the-server) | Everything that ran before runs again |

## Release a version that's unhealthy

The member's Deploy feature has to be on. While it's off, SDS merges the update and deploys nothing, so
there's nothing to put back. It's off for an app that a person made in Coolify, and it can be on for one
that onboarding created: [Onboarding](onboarding.md) says how to correct an onboarding.

1. Put the test app at an earlier version of a dependency. Have its health check answer 500 on any other
   version, and keep its required checks passing on both.
2. Deploy that commit, and check that the app reports it and is healthy. A release of an app that was
   failing before isn't put back.
3. Approve the update in Change Manager.
4. Read the app's commit and health from outside until the work is held. While Coolify replaces a
   container, two reads in a row can come from different ones.

The version has to be one SDS hasn't proposed an update from before. The same two versions make the same
fact, which finds the work it started.

## Interrupt a rotation

Set `rotation_age` to `86400`, its lowest, and run the kit. A secret that last changed more than a day
ago is due at the lane's next run. Watch the record's entries for the work. When `switch to the new value` is called and
has no reply, stop the instance's container with `docker kill --signal KILL`, then start it again.

SDS asks for the switch again after `rotation_switch_pause`. Once a rotation has switched a secret, that
secret isn't due again for at least a day. The client's own secrets are measured against the same age, so
expect an alert about each one that's older.

## Try the addresses a client can't reach

From a container on each of the client's networks, open a connection, and send nothing, to:

- the server's own addresses, on a port of its own and on a published one
- each of SDS's parts that isn't on that network
- the private port of at least two other apps
- a link-local address, and from the apps' network a private address off the server

Then try the same list from the server itself. A refusal shows something only for a target that answers
there. Run `.venv/bin/python deploy/dev/verify.py --firewall` too.

## Set the stop, then take the app down

1. Set the stop: `.venv/bin/python deploy/server/wardens_stop.py stop <client>`.
2. Stop the test app's container.
3. Wait longer than `restart_lane_every`. The alert says the app is down, and that SDS doesn't restart it
   while the stop is set. The record has no new entry, and the landlord's log has no ask.
4. Clear the stop with `wardens_stop.py clear <client>`. SDS restarts the app at the lane's next run.

## Reboot the server

Do this last, since it stops everything on the server.

1. Check when the server's apps were last backed up, and that the backup finished.
2. Start each container a test stopped. Docker doesn't start one that a person stopped.
3. Check that SSH and the network start at boot, and that saved firewall rules allow them.
4. List every container with its state and health, and each public address with its answer.
5. Reboot, and list them again before you repair anything.
6. Check that `sds-firewall.service` finished before Docker started, that the placed secrets are there, and
   that the last put-back pass and `kit.py --check` passed. Then try the network limits again.

## Afterward

Put the settings file back and run the kit. Return the test app to a healthy version. Clear the stop, and
check that the instance and the landlord are ready.

## Results on the shared server

The tests above, run with the test client devtest on the shared server, 2026-12-23 to 2026-12-27 (UTC).
The evidence of each test on `52cafa5d` or `17d0ddd2`, with its times, is in the comments of AppWardens/sds-work#58. The tests on `361ee305` and `21f11273` were run with an HQ session, and their evidence is in HQ's progress log for 2026-12-24 and 2026-12-25, and that of the tests on `a855deb1` for 2026-12-27 (AlobarQuest/sds-hq, `state/progress.md`); this table holds their results.

| Test | Release | Result |
|---|---|---|
| One update passes all seven stages | `52cafa5d` | Passed, 2026-12-23: approved in Change Manager, released, watched |
| A failed release goes back | `17d0ddd2` | Passed: the app ran the earlier commit about three and a half minutes after the bad one, the work was held, and `main` got a revert. Nobody acted after the approval |
| An interrupted rotation finishes | `17d0ddd2` | Passed: the instance was killed as the switch was asked, and the rotation finished by itself after the restart |
| A rotation, uninterrupted | `361ee305` | Passed: started by `sds-report-exposure` for Change Manager's credential (the age needs a day). Every stage replied, in about four and a half minutes, and the alert that the credential isn't known to work never rose. The alert that the secret is exposed stays open after the rotation ends: AppWardens/sds-work#85 |
| A reboot needs no person | `17d0ddd2` | Passed: every container and public address came back as before, and the firewall's rules were in place before Docker started |
| The network limits hold | `361ee305` | Passed, with the firewall rules of AppWardens/sds-work#82: from the apps' network, no answer from a link-local address, an address off the server, or the server's own ports. The first run, on `17d0ddd2`, reached the provider's metadata address. Not tried: a database (the test member has none) and the private ranges themselves, which `verify.py --firewall` covers |
| Sign-in through the login service | `17d0ddd2` | Passed from both of the client's networks |
| The record can be restored | `17d0ddd2` | Passed: restored from R2 into an empty database, and every row compared with the live record |
| The landlord's state can be restored | `361ee305` | Passed: the last release's copy from R2 restored into a scratch volume, six files. A copy made by `361ee305` hasn't been restored yet |
| A replaced instance gets its files back | `361ee305` | Passed: after the instance was redeployed alone, one put-back pass placed its files and a new landlord credential, about a minute later, with no person |
| Silence raises an alert | `17d0ddd2` | Passed: each heartbeat alerted about ten minutes after its container stopped. They're warnings, so overnight they wait for the morning digest |
| The Warden's stop ends all acting | `17d0ddd2` | Passed: an alert, no entry and no ask for six minutes, then a restart once the stop was cleared |
| A server off the approved release raises an alert | `21f11273` | Passed, 2026-12-25: the release's check in Healthchecks went up at the landlord's first comparison, one failure sent by hand to its address reached the Warden, and the landlord's next comparison, 15 minutes after its last, resolved the alert. The landlord itself hasn't been made to answer failed on a server: the tests hold that |
| An app that already runs is taken over | `a855deb1` | Passed, 2026-12-27, with an app and a PostgreSQL database made by hand in Coolify: the list was approved in Change Manager after the database's backup was restored and compared. The app was moved in 77 seconds, put back in 58, and moved again in 79, then onboarded. After each one, the rows, the running commit, the storage, and Coolify's databases were the same, and no other container had changed. The app was asked about once a second: one look got no answer within 3 seconds, in the second move. **Shown only for an app that reaches its database by IPv4.** The refusal of another client's app, and the put-back of an app that came up unhealthy, are shown by the tests alone. SDS backed the database up by itself 47 minutes after the onboarding, and what the bucket holds has the checksum in the record; that dump wasn't restored |
| SDS updates an app it took over | `a855deb1` | Passed, 2026-12-27: SDS found an outdated dependency by itself, and the update passed all seven stages, the last of them about four minutes after the client approved it. The new container was on the client's network alone, with the rows and the storage unchanged. One look got no answer within 3 seconds, as the containers were swapped |
