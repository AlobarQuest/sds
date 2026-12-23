# The approved releases, and whether they run

`deploy/releases.toml` is the list of approved releases of SDS, oldest first. Its last entry is what
every server should run. Each landlord reads the list from this repository's `main`, compares it with
its own container and each of its clients' instance and Change Manager, and raises an alert when one of
them has run something else for too long.

The list deploys nothing. A release is put on a server by [the kit](server-run.md) and Coolify, as
before.

## Adding a release

A person approves a release by merging a pull request that adds its entry. [A release of SDS on a
server](release-of-sds.md) says how that release then goes on.

1. Choose the commit on `main`. Open its run of the `Images` workflow. Once every job passed, the summary
   has one line for each image, with its registry digest after the `@`.
2. Add an entry at the end of `deploy/releases.toml`, in the shape the comment at its top shows: the
   commit's full id, the date it's approved, and the digest of each of `sds-landlord`, `sds-instance`,
   and `sds-change-manager`. The base image isn't in the list.
3. Merge it. The landlords read it within 15 minutes, or a few more while GitHub still gives the file it
   had. Every part that runs an earlier release is behind from then, and has the time limit below to be
   brought up to it.

`make check` refuses a list that isn't of its shape, and any change to an entry that's already on `main`.
To go back to an earlier release, add its commit and digests again as a new entry, with the new date.

## What the landlord compares

Every 15 minutes, and at its start, it compares the digest each container was created from with the
newest entry's:

| Answer | When | Heartbeat |
|---|---|---|
| Passed | Every part runs the approved digest, or has been behind for no longer than the limit | Success |
| Failed | A part has been behind for longer than the limit | Failure, which says each such part, the digest it runs, and the one approved |
| Couldn't check | A container isn't running, or can't be told; its image isn't named by a digest; the list can't be read, isn't of its shape, has no entry, or has lost one it had; or the note below can't be used | None |

When one part failed and another couldn't be checked, the whole is failed. Each answer but passed is a
JSON log line named `the running release`, with its `reason`. A part that's newly behind has one too, `a part
doesn't run the approved release`, before any alert. None of this changes `/health/ready`: a landlord
that's behind still answers every ask.

## The time limit

`SDS_LANDLORD_RELEASE_LIMIT_SECONDS`, in `[landlord]` of the settings file, is how long a part may be
behind: 24 hours when it's left out. A new entry starts the time again for every part. Moving to another
digest that isn't the approved one doesn't, and nor does a restart of the landlord.

When each part was first behind is kept in `running-release.json`, in the landlord's state folder, and
goes in the nightly copy of its state. If the log says that note isn't of its shape, or that the list has
lost an entry it had when that was meant, look at the file, then delete it. Every part's time then
starts again:

```sh
docker exec <landlord> rm /var/lib/sds-landlord/launches/running-release.json
```

## The alert

The answer goes to a heartbeat address of its own in the self-hosted Healthchecks, apart from
[the landlord's](server-run.md#the-landlords-health-and-heartbeat). Healthchecks alerts on a failure, and
on silence, which is what couldn't check becomes when it lasts. Until the address is placed, only the log
says any of this.

1. In Healthchecks, add another check for this landlord, with a period of 15 minutes, a grace time of 1
   hour, so a restart or a deploy raises nothing, and its alerts going to alert-hub. Let it take both GET
   and POST pings: a ping with a message is a POST.
2. Store its ping address in Bitwarden, in the landlord's project, with its ID in the settings file as
   `landlord_release_heartbeat_address`, in `[secrets]`, and run the kit. The put-back pass puts it back
   if it's lost. With no ID there, place it by hand: on the server, as root, run this, paste the
   address, and press Enter. It's a secret, so it never goes on a command line:

   ```sh
   read -rs address && printf %s "$address" | docker exec -i <landlord> sh -c \
     'f=$(mktemp -p /run/sds) && cat > "$f" && chmod 400 "$f" && mv -f "$f" /run/sds/release-heartbeat-address'; unset address
   ```

3. Within 15 minutes the check in Healthchecks is up, once the list has an entry and every part could be
   checked.

## Merges that wait for a release

A merge on `main` that no entry approves yet isn't a part that's behind, and raises nothing. Once a
week, one log line, `merges since the approved release`, and the next success's message in Healthchecks
say how many came after the newest entry's commit. One that changes only `deploy/releases.toml` isn't
counted. When they couldn't be counted, or there are more than 1,000, the line says so, with the reason.

## A server that's already running

Every setting here has a default, so a settings file made before them still works, and so does a landlord's
service made before them. That service doesn't pass the three settings on, though: the landlord runs on
their defaults. If the settings file gives one another value, each run of the kit restarts the landlord,
which comes back on the defaults, and then stops at the service, until the service is made again from the
kit's compose file.
