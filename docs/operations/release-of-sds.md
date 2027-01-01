# A release of SDS on a server

How a new version of SDS goes onto a server that [the kit](server-run.md) set up, in what order, how each
step is checked, and the way back. A person runs it, on the server, as root, from the repository's root. The
steps rest on the kit's code and Coolify 4.7.13's API. A release with no migration has run on a real server, on
2026-12-24. The migration's steps and the way back haven't, so read each line of a first one.

**The order:** the landlord; then the client's instance: the check on a copy of its record, the migration, the
instance, and Change Manager. The Warden names the instance that goes first. It's watched there, and then the
rest follow, until every one is on the same version (rule 17).

**One step back, and no more.** Each release keeps to this, and `make check` holds the first three:

- The last release reads whatever this one adds to the record. A new kind of entry, or a new field, is
  [read one release before it's written](#the-list-of-what-the-last-release-reads).
- A release adds one migration at most, and an instance starts on a record one migration ahead of its code.
- The landlord takes the last release's asks as well as this one's.
- A migration leaves a record that the last release can still read and add to: it adds, and doesn't rename or
  remove. A person reads it for that. A field the last release needs is still written.
- A new value in a field the last release reads, such as a new stage or a new answer, is also read one release
  before it's written. No check sees one, so a person does.

## Before

Have the release's full commit, and each image's digest from the `Images` workflow's job summary for that commit.
`<last>` is the commit the server runs now, and `<new>` is the release's. Its entry in `deploy/releases.toml` is
added, as [the approved releases](releases.md) says, before step 1 below: a server gets only an approved release.

1. **Look at what changes:**

   ```sh
   git fetch origin
   git diff --stat <last> <new> -- src/sds/record/schema/versions deploy/server/landlord.compose.yaml \
     deploy/server/server.example.toml
   ```

   | What changed | What it means here |
   |---|---|
   | `schema/versions` | There's a migration: do [the record's step](#2-the-record). With none, skip its commands but the first |
   | `landlord.compose.yaml` | The kit uses this file only when it first makes the landlord. In Coolify, open the service `sds-landlord`, choose to edit its compose file, put the new file's text in, and save, just before [the landlord's step](#1-the-landlord). If the change is to its volumes or its access, ask the Warden first: the last release's kit then refuses the new landlord, so the way back stops there |
   | `server.example.toml` | A setting may be new: add it to the server's settings file below |

2. **Set the Warden's stop, and pause the put-back pass.** With the stop set the instance starts nothing, so no
   launch or deploy is under way while its landlord changes. Go on only once both answer `passed`:

   ```sh
   .venv/bin/python deploy/server/wardens_stop.py stop <client>
   .venv/bin/python deploy/server/put_back.py --pause
   ```

3. **Keep the settings file as it is, for the way back,** and take the release's code:

   ```sh
   cp -p <settings file> <settings file>.last
   git checkout --detach <new>
   uv sync --frozen
   ```

4. **Change the settings file:** `landlord`, `instance`, and `change_manager` in `[images]`, each with its new
   digest, and each new setting. Leave `record`, the database's own image, as it is: this page doesn't move it.
   **Drop `landlord_credential` from `[secrets]` if the file has it.** This release's kit and put-back pass refuse a
   file with that line, as `secrets.landlord_credential: nothing declares it`, and make the credential instead. Keep
   the Bitwarden secret it names until you won't take [the way back](#the-way-back), since the last release's kit
   reads it by `<settings file>.last`. Then delete it.

   **With more than one client on the server,** steps 2 to 4 are for every client: set each one's stop, keep each
   settings file, and change `landlord`, and each new setting, in all of them. The kit compares them, and stops while
   they differ. Then do [the landlord](#1-the-landlord) once, with any client's file, and each step after it for one
   client at a time.

## 1. The landlord

Remove its container, and run the kit. Its state and its secrets are on its volumes, which stay.

```sh
docker ps --all --filter name=landlord- --format '{{.Names}} {{.Image}}'
docker stop --time 60 <landlord> && docker rm <landlord>
```

Wait until Coolify's page for the service `sds-landlord` no longer says it's running, which takes up to a minute or
two. Until then Coolify refuses to start it, and the kit stops at `landlord` with `Coolify answered 400, not 200`:
nothing is wrong, so wait and run the kit again. Then:

```sh
.venv/bin/python deploy/server/kit.py <settings file>
```

The kit starts the landlord on the new image, and **then stops, failed, at `instance`**: `<client>-instance runs
another image than the settings pin; it's left as it is`. That's this step's end. The run has also written the
instance's new settings to `/opt/sds/<client>/instance.settings.toml`, which the next step reads. A stop at any
other step is a fault: read its `reason`.

**Check it.** The digest is the settings file's, and every check of its health but `state_backup` is `passed`. `credential_ages` can say couldn't check here, for a client whose landlord credential was made before the landlord kept their times; it passes once the kit makes a new one in step 3 ([An exposed secret](exposed-secret.md#a-secret-thats-only-old)):

```sh
docker inspect --format '{{.Config.Image}} {{.State.Running}}' <landlord>
docker exec <landlord> /app/.venv/bin/python -c \
  "import urllib.request as u, urllib.error as e
try: print(u.urlopen('http://127.0.0.1:8080/health/ready').read().decode())
except e.HTTPError as error: print(error.read().decode())"
```

`firewall` takes a few minutes to pass on a new container.

## 2. The record

1. **Stop the instance.** The record is copied only while nothing is connected to it:

   ```sh
   docker stop --time 120 <client>-instance && docker rm <client>-instance
   ```

   With no migration in the release, go on to [the instance's step](#3-the-instance-and-change-manager).
2. **Let the record's owner make the copy.** Its role can't create a database, and gets that for this step alone.
   `<record>` is the record's container, which is its database's uuid in Coolify, and `sds_owner` is
   `record_owner_role` in the settings file:

   ```sh
   docker exec <record> sh -c \
     'psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 -c "ALTER ROLE sds_owner CREATEDB"'
   ```

3. **Check the migration on a copy.** `<image>` is the new instance image, with its digest. Paste the owner's
   password, which is `secrets.record_owner_password` in Bitwarden, and press Enter. The server needs free disk
   for a second record:

   ```sh
   as_the_owner() {
     read -rs password && printf %s "$password" | docker run --rm -i \
       --network sds-<client>-instance --memory 640m \
       --volume /opt/sds/<client>/instance.settings.toml:/etc/sds/settings.toml:ro \
       --entrypoint "/app/.venv/bin/$1" <image> --settings /etc/sds/settings.toml; echo "exit $?"
     unset password
   }
   as_the_owner sds-check-record-copy
   ```

   | Exit | `answer` | What to do |
   |---|---|---|
   | 0 | `passed`: every entry is there after the migration, unchanged | Go on |
   | 1 | `failed`: `reason` names each entry that isn't | Don't release. Do step 5, and then take [the way back](#the-way-back) |
   | 2 | None: the settings or the password were refused | Mend what the line names, and run it again |
   | 3 | `couldn't check`: `reason` says why | As the next table says |

   | `reason` | What to do |
   |---|---|
   | `there's no migration to apply to this record`, or `the record holds no entry` | There's nothing to check. Go on: `sds-migrate-record` runs with no check |
   | `something is connected to the record's database` | The instance still runs, or the landlord is backing the record up. Wait, and run it again |
   | `the owner's role may not create a database` | Do step 2 |
   | `the copy, <name>, isn't dropped` | It holds the record's entries. Run the check again, which drops it first |
   | Another | Don't release until it's understood |

   The copy is gone after each of these but `isn't dropped`. The record isn't changed.
4. **Migrate:**

   ```sh
   as_the_owner sds-migrate-record
   ```

   It makes the same check again, just before, and applies nothing unless that passed. So no pass is kept anywhere,
   and none can be claimed. It exits 0 with `the record's migrations and grants are applied`. Any other exit has
   applied no migration, unless its last line is one of these:

   | Last line | What to do |
   |---|---|
   | `the migrations or grants failed` | Run it again |
   | `the running role holds rights it isn't meant to have…` | The migrations are applied. `rights` names each right, and whom the role holds it through. Take each away as the database's administrator, since the command takes none away, and run it again |
   | `couldn't check: the running role's rights can't be read` | The migrations are applied. Run it again |

5. **Take the owner's extra right back,** also when a step before failed:

   ```sh
   docker exec <record> sh -c \
     'psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 -c "ALTER ROLE sds_owner NOCREATEDB"'
   ```

## 3. The instance and Change Manager

1. **Give Coolify each new image.** The kit doesn't change the image of an application it made. `<app>` is the
   application's uuid, in its address in Coolify: do this for `<client>-instance`, and again for
   `<client>-change-manager`. `<64 hex>` is what follows `sha256:` in its new image. Paste Coolify's API token,
   `secrets.coolify_token` in Bitwarden:

   ```sh
   read -rs token && printf 'Authorization: Bearer %s' "$token" | curl --fail-with-body --silent --show-error \
     --request PATCH --header @- --header 'Content-Type: application/json' \
     --data '{"docker_registry_image_tag": "<64 hex>"}' \
     https://<coolify host>/api/v1/applications/<app>; unset token
   ```

2. **Remove Change Manager's container.** Its name starts with its application's uuid:

   ```sh
   docker ps --filter name=<app> --format '{{.Names}} {{.Image}}'
   docker stop <change manager> && docker rm <change manager>
   ```

3. **Run the kit.** It deploys the instance, places its files, waits until it's ready, and then does the same for
   Change Manager. It places no secret in a container of another image than the settings file's:

   ```sh
   .venv/bin/python deploy/server/kit.py <settings file>
   ```

   It ends with `"run": "done"`, or at the person's step it ended at before the release. A stop at `instance` or
   `Change Manager` for `another image` means that Coolify still holds the last one: do step 1 for it, remove the
   container the kit just had made, and run it again.
4. **Check each.** Both digests are the settings file's, and `/health/live` gives `<new>` as the commit:

   ```sh
   docker inspect --format '{{.Config.Image}} {{.State.Running}}' <client>-instance
   docker ps --filter name=<change manager's app> --format '{{.Names}} {{.Image}}'
   docker exec <client>-instance /app/.venv/bin/python -c \
     "import urllib.request as u; print(u.urlopen('http://127.0.0.1:8000/health/live').read().decode())"
   ```

   An instance on a record that isn't migrated doesn't start: `docker logs <client>-instance` says `the instance
   refuses to start on its record`. One that can't read its record says `the instance couldn't check its record`,
   and Docker starts it again until it can.

   While only one of the two is the new release, Change Manager's pages may say that the works couldn't be read, and
   nothing can be answered there. They never show a wrong list. It ends once both are the new release.
5. **Resume the put-back pass, and clear the stop** once you've looked at the instance, unless the stop was set
   before the release for another reason. After the resume, wait two minutes for a pass to finish: until one
   has, `last put-back pass` fails, since none could finish during the pause. Clear the stop only once every step
   of the check passed:

   ```sh
   .venv/bin/python deploy/server/put_back.py --resume
   .venv/bin/python deploy/server/kit.py --check <settings file>
   .venv/bin/python deploy/server/wardens_stop.py clear <client>
   ```

6. **Write down what runs where,** as [Putting SDS on a server](server-run.md) says, and
   [write the list again](#the-list-of-what-the-last-release-reads).

## The way back

Back to the last release, and no further. The instance and Change Manager go back. **The record stays as it was
migrated,** since the last release runs on it, and so does the landlord, since it takes the last release's asks.
Never take a migration back.

1. Set the stop, and pause the put-back pass, as [before](#before). If the record's step was begun, do its step 5.

   If the landlord goes back too, first finish or take back each
   [move to the landlord's build](move-to-the-landlords-build.md) that isn't done: a file in `<state>/build-moves/` whose
   `state` is `moving` or `going_back`. A landlord from before that command doesn't read those, so a deploy could reach
   the application that's being stopped.

   Then look for rotations that haven't finished. This only reads the record, and gives every one, also while Change
   Manager's pages can't be read. `<record>` is as in [the record's step](#2-the-record):

   ```sh
   docker exec -i <record> sh -c 'psql -U "$POSTGRES_USER" -d sds_record -v ON_ERROR_STOP=1' <<'SQL'
   SELECT first.work, first.body->>'secret' AS secret, place.stage AS stands_at,
          (SELECT string_agg(closed.stage, ', ' ORDER BY closed.number) FROM record.entries closed
            WHERE closed.work = first.work AND closed.kind = 'Closed') AS closed_at
     FROM record.entries first LEFT JOIN LATERAL (
       SELECT stage, round FROM record.entries moved
        WHERE moved.work = first.work AND moved.kind = 'Moved' ORDER BY number DESC LIMIT 1
     ) place ON true
    WHERE first.kind = 'SecretToRotate' AND NOT EXISTS (
      SELECT FROM record.entries line
       WHERE line.work = first.work AND line.kind = 'StageLine' AND line.stage = 'Watch and report'
         AND line.stage = place.stage AND line.round = place.round
         AND line.body->>'outcome' IN ('done', 'nothing was needed'))
    ORDER BY first.at, first.work;
   SQL
   ```

   - Each row is a rotation that hasn't finished, with the secret it rotates. No row means that every one has.
   - A row with `closed_at` alone doesn't mean it ended. A rotation closed at Make or later still acts, until its
     deletes are done and it's no longer listed.
   - One closed before Make, at Intake, Propose, or Decide, has ended too, and so has one closed a second time, which
     has two stages in `closed_at`.
   - A work of any kind that SDS stopped before Make, and the Warden then closed there, shows as stopped again on the
     last release, which doesn't count that close. It starts nothing there, and has ended again on this release.
   - An error means that you couldn't check. Don't go back until it gives an answer.

   Don't go back while either of these is so:

   - **A rotation of `record_password` hasn't finished.** The last release can't finish it, and may not open the record
     until it has.
   - **Two or more rotations of one secret haven't finished.** The last release doesn't know that one waits for the
     other, and would run both at once.

   **Don't go back once [a moved app is onboarded](take-over.md#onboarding-the-moved-app),** either, until the Warden
   says what happens to that member. The last release doesn't know that the app is the member's, so its `sds-onboard`
   would propose turning the app's features off.

   **Don't go back while the server has more than one client,** either. The last release's kit serves one: it stops
   at `landlord's one client`, and changes nothing of the landlord's. So add a second client only once you won't take
   the way back from this release.

   Clear the stop, let them finish, and set the stop again. Clearing the stop doesn't end a rotation that's stuck: see
   [A rotation that's stuck](exposed-secret.md#a-rotation-thats-stuck).
2. Remove both containers:

   ```sh
   docker stop --time 120 <client>-instance && docker rm <client>-instance
   docker stop <change manager> && docker rm <change manager>
   ```

   One that isn't there is fine.
3. Give Coolify the last image of each, as [the instance's step 1](#3-the-instance-and-change-manager) does, with the
   digests in `<settings file>.last`.
4. Take the last release's code and settings file, but keep the landlord's new image in it:

   ```sh
   cp -p <settings file> <settings file>.new
   cp -p <settings file>.last <settings file>
   # In <settings file>, set `landlord` in [images] to the new release's, as in <settings file>.new. Then:
   git checkout --detach <last>
   uv sync --frozen
   .venv/bin/python deploy/server/kit.py <settings file>
   ```

   If the landlord hadn't moved yet, leave its image as it was.
5. Check both digests, and that `/health/live` gives `<last>`. Then resume the pass, and clear the stop.

If the landlord itself is what's wrong, ask the Warden before going back to its last image: nothing checks that
the last release's landlord reads the state the new one wrote. Three things are known of it:

- **Its list.** This release's kit gives the client's record a `role`, and the last landlord refuses a list that has
  one, so every ask would be refused. So do all of the steps above first, with the new landlord still running: the
  last release's kit, in step 4, writes the list without it. Then, before you remove the new landlord's container,
  look:

  ```sh
  docker exec <landlord> grep -n role /var/lib/sds-landlord/clients.toml
  ```

  If it still gives a line, take each
  `role` out with [the list's own command](server-run.md#changing-the-landlords-list), and look again. Never edit the
  file in place. Without a `role`, a rotation of the record's password couldn't check, and changes nothing. The new
  release's kit writes it again when you go forward, for each client by a run with its file.
- **When each client's credential was made.** The last landlord leaves that file as it is, and doesn't watch the
  ages. A credential it makes has no known time, so the new landlord raises that one until there's another.

- **A takeover's move.** This release is the first that [moves an app](take-over.md#moving-the-app). The last landlord
  reads each move's record, and [holds the networks it names](take-over.md#what-the-landlord-holds-for-a-move), but it
  doesn't know the names that this release's hosting gives an app's containers. So the next container Coolify makes of a
  moved app stays on the shared network, and the last landlord says that it isn't named for the app. It has no command to
  finish a move or put an app back either. Look first, with the new landlord still running:

  ```sh
  docker exec <landlord> sh -c 'grep -Ho "\"state\": \"[a-z_]*\"" /var/lib/sds-landlord/launches/moves/*.json'
  ```

  No such file is fine, and so is `put_back` once its put-back has passed. Run a put-back again if you aren't sure that
  it did. With any other state, don't go back until the Warden says what happens to
  that app: [put it back](take-over.md#putting-the-app-back) first, if its member isn't onboarded yet, which that page
  says how to find out. Don't deploy or
  restart a moved app while the last landlord runs.

To go forward again, start from the top. A record that's migrated already has no migration to apply.

## The list of what the last release reads

`src/sds/record/last_release.toml` names the last release's commit, its last migration, and each kind of entry it
reads, with its fields. The last release is the newest commit a server was deployed from. `make check` fails when
this code writes a field the list doesn't have, makes an entry of a kind it doesn't have, or adds a second
migration.

**After each release,** once every server is on it, in a pull request of its own, from a workstation:

1. Write the list from the release's own code, and take it to a branch from `main`:

   ```sh
   git checkout --detach <new>
   uv sync --frozen
   .venv/bin/python -m sds.record.last_release <new>
   cp src/sds/record/last_release.toml /var/tmp/last_release.toml
   git checkout -- src/sds/record/last_release.toml
   git checkout -b last-release origin/main
   cp /var/tmp/last_release.toml src/sds/record/last_release.toml
   ```

2. In `tests/landlord/last_release/asks.json`, write each ask as the release sends it, and take the old shape out
   of the landlord.

Until then, the list and the asks are the release's before.

**To add a field or a kind of entry,** in two releases:

1. The first reads it and doesn't write it. A field that's read goes in `READ_AHEAD`, in
   `src/sds/record/last_release.py`, as a body that holds it. A kind goes in the record's list of kinds and its
   samples, and nothing else makes one: `make check` fails on any other file that does.
2. Once that one is out and the list is written again, the next writes it, and takes it off `READ_AHEAD`.

**To change one of the landlord's asks:** the landlord takes the new shape and the old one, and the old one stays
in `asks.json` until the release is out.

## A server set up at an earlier release

The landlord's list may have no `role` for the client's record. The kit writes it, from `record_role`, when it runs
at [the landlord's step](#1-the-landlord). Until then a rotation of the record's password couldn't check its switch,
and changes nothing.

Two things its settings and its files may lack:

- **`make_step_ask_pause`,** in `[instance]`. It has no default, so the kit refuses a settings file without it, and
  names it. `deploy/server/server.example.toml` gives `30`. The last release's instance may not know it, so the
  way back uses the settings file kept before.
- **The Warden's stop's file,** `/opt/sds/<client>/wardens-stop`. When the server has none, the kit's first run
  sets the stop, and so does [Before](#before)'s step 2. The instance acts on nothing until a person clears it.

A release from before this page has no check of its record at its start, and says it isn't ready on one that's a
migration ahead. So the first release with this page can go back only while the record has no new migration.
