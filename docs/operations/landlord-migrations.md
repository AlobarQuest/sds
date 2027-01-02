# The landlord's builds and migration runs

How to turn on the landlord's migrate ask (D-172, D-173, `src/sds/landlord/migrations.py`), and its
builds of members' apps (`src/sds/landlord/app_images.py`). Until its three settings are set, every
migrate ask, and every deploy of an app the landlord builds, is couldn't check, and nothing is built
or run.

## Which apps the landlord builds

Every app `POST /v1/create-app` makes, and each one that [the Warden moved to it](move-to-the-landlords-build.md). Coolify runs the image and isn't told the repository: the
landlord keeps the app's repository, branch, folder, and Dockerfile in
`<state>/app-sources/<client>.<app>.json`. An app made before that, listed by hand, or taken over is
built by Coolify until it's moved, and is deployed and migrated as before. `/health/ready` gives `apps_coolify_builds`,
how many of those are left, a Change Manager listed by hand among them. It changes no status, and says
`couldn't count` when it couldn't be made.

## What a deploy of such an app does

`POST /v1/deploy` with `{"resource": "<app name>", "commit": "<40 hex>"}`:

1. Refuses an app that isn't the client's, and a commit that isn't on the app's branch.
2. Reads from Coolify, before it builds or changes anything, that the app names the landlord's own image
   and that its health check is on. If either isn't so, or can't be read, it's couldn't check.
3. Uses the commit's image if it's there, from a migration, an earlier ask, or an earlier deploy.
   Otherwise it builds it as a migration's is built (step 4 below), within the same limits and the
   client's share, on a proven network of the build's own, named `app-build-<fingerprint>`. The image
   is `images.invalid/app-<random>:<commit>`, a name no registry answers for, made up at the create, or as its
   move begins, and kept with the app's source, so no other client's Dockerfile can name it.
4. Waits while a deployment of the app is under way in Coolify, whoever asked for it and for whichever
   commit, a restart too. Nothing is named or started meanwhile. Then, when the app runs the commit's
   image already, it isn't restarted: a setting changed since the app started needs a restart
   (`POST /v1/restart`).
5. Otherwise reads both of step 2 again, names the image in the Coolify app
   (`PATCH /api/v1/applications/{uuid}`, its `docker_registry_image_tag` and `git_commit_sha`), reads the
   whole name back, and starts it (`POST /api/v1/deploy?uuid=...`). Coolify tries to pull the image, fails, and runs the one on the
   server. It starts the new container beside the old one, and stops the old one only once the new one
   passes Coolify's health check. One that doesn't pass is stopped, and the old one goes on.
6. Answers `202` once the app's running container has the built image's id, Docker says it's healthy,
   and no deployment is under way. A container that gives no health isn't healthy. The waits of step 4 and
   of this one take 5 minutes together at most. After that it's couldn't check, and its log line says why.

Asking again after couldn't check is safe: a deployment that's still going, such as one whose start's
reply was lost, or one from before the landlord was restarted, is waited for, and no second one is started.

**The health check is Coolify's own,** on by the create, as it was for the apps Coolify builds. It asks for `/` on
the app's port, from inside the container, with `curl` or `wget`, so the image needs one of them, and an answer
below 400. For an app with no page at `/`, set the health check's path in Coolify to the app's own health address
before its first deploy. It stands in place of a `HEALTHCHECK` in the Dockerfile. Don't turn it off: Coolify
then stops the old version without waiting for the new one, since it doesn't read an image's own
`HEALTHCHECK`. With it off, each deploy of the app is couldn't check, with `the app's health check is
off in the hosting (health_check_enabled)` in the landlord's log, and nothing is built or changed. Turn
it on in Coolify, and ask again. A container that was started while it was off goes on giving no health, and
a deploy of the commit that it runs doesn't restart it: when the log says `the app's container gives no
health`, restart the app in Coolify, and ask again. The create asks for it on, and doesn't read it back, since each deploy does.

A build that failed, or a Dockerfile that needs BuildKit, is refused, `{"refused": "build_failed"}`,
and nothing in Coolify is changed. For BuildKit the landlord's log says which line uses what
(`the app's Dockerfile can't be built here`). One that's late, doesn't fit the share, or has no proven
network is couldn't check, and nothing in Coolify is changed either.

While an app is moved to the landlord's build, or back, its deploys and migrations are couldn't check until that's done.

Asks for one app take turns. An instance that stopped waiting asks again, and finds the build going or
the image there. The newest ask is the one that's deployed, by when each came in, also when an older one
is held up in a check. Once a newer ask for another commit has passed its checks (step 1), the older
one changes nothing, and is couldn't check. A newer one that's refused there stops nothing.

Don't change the image's name in Coolify. A deploy sets only its tag, and never starts another image: it's
couldn't check, with `the hosting names another image for the app than the landlord's own` in the log, until
a person puts the name in `<state>/app-sources/` back. Find out first who changed it, and why.

If the landlord itself goes back to a release from before this, it can't deploy these apps, and answers
couldn't check or refused: Coolify doesn't know their repository. They go on running, and deploy again
once the landlord is moved forward.

To go back, deploy the earlier commit. The reaper keeps each app's newest 3 images. It removes an
older one, named first in a log line, only when no container uses it and the app doesn't name it. One
that's gone is built again.

## What a migration does

An instance's Release asks `POST /v1/migrate` with
`{"app": "<app name>", "resource": "<database name>", "command": "migrate", "commit": "<40 hex>",
"ask_id": "<id>"}`, after the merge and before the deploy. The landlord:

1. Picks the app and the database from that client's own list, and refuses either one not on it.
   For an app the landlord builds, the source is its own record. For another, it reads the app's
   source from Coolify (`GET /api/v1/applications/{uuid}`: its `git_repository`,
   `base_directory`, and `dockerfile_location`, for an app whose build pack is `dockerfile`), and
   refuses a repository not on the client's list.
   It refuses a commit that isn't on the app's branch, `{"refused": "commit_not_on_branch"}`: it
   takes the branch from the same place (in Coolify, the app's `git_branch`) and asks GitHub's compare of the branch
   with the commit, with its own App's token. The commit must be the branch's head or behind it. A
   branch read or a compare that fails is couldn't check. Either way nothing is fetched, built, or
   run. The deploy ask (`POST /v1/deploy`) makes the same check before it deploys.
   Then it compares the databases. The run uses the app's own variables, so it changes whichever
   database they name. The landlord reads them (`GET /api/v1/applications/{uuid}/envs`; the token
   needs `read:sensitive`), and the asked database's host from Coolify (the host in
   `GET /api/v1/databases/{uuid}`'s `internal_db_url`), which must be the uuid on the client's list.
   Each variable whose value holds a `postgres://` or `postgresql://` address counts, and so does
   `PGHOST`:

   | The hosts they name | The answer |
   |---|---|
   | All the asked database's | It goes on |
   | All others | Refused, `{"refused": "wrong_database"}` |
   | None, some of each, one that can't be read, or a read of Coolify that fails | Couldn't check |

   An address can't be read when it gives no host or several, names a host in its options (`host`,
   `hostaddr`, `service`, `servicefile`), or has a `/`, `?`, `#`, or `@` in its password that isn't
   percent-encoded. `PGHOSTADDR`, `PGSERVICE`, and `PGSERVICEFILE` can't be read either. A host in a
   variable of any other name, such as `DB_HOST`, isn't seen. The reason is in the landlord's log, and never holds a value. To fix either
   answer, correct the app's variables in Coolify, then retry the work.
2. Refuses a command the npm toolchain module doesn't declare, or a commit that isn't 40 lowercase
   hex characters (`400`).
3. Checks the run's limits fit the client's share, with its launches and created resources.
4. Fetches the commit's files from GitHub itself, by the commit, with its own App's token for the
   one repository, and builds the image from the app's folder with its Dockerfile on the server's
   Docker, tagged `migration-<fingerprint>:<commit>` and labelled `sds.landlord=migration` with its
   client and commit. No build argument and no secret go in. The Dockerfile's `RUN` steps run on a
   network of the build's own, named `migration-<fingerprint>`, from the reserved range, which the
   firewall's probe checks first, as it does a launch's. With no proven network, nothing is built,
   and the answer is couldn't check. The network is removed as the build ends, before the run. One a
   stopped landlord left is removed by the reaper once past its time limit, or when the same ask is
   asked again.
   A build that ran and failed is refused, `{"refused": "build_failed"}`: the work is stuck at
   Release, nothing is deployed, and the refusal is in the reply the alert names. Neither the reply
   nor the log holds the build's output, so build the commit yourself to see why. After a fix
   outside the commit, such as a registry that was down, retry the work: it builds again. A build
   Docker didn't start, one past its time limit, or one whose end the landlord never saw is couldn't
   check.
   For an app the landlord builds, the image and its network are the app's own, named as a deploy's
   are, and the deploy after the migration uses the same image.
5. Runs the command once from the image, with the variables it compared in step 1 as its
   environment, on the client's apps network, within the limits. Neither the variables nor the
   run's output is logged or replied, and the container's log driver is `none`, so Docker keeps none.
6. Removes the container, and the image unless it's one the landlord keeps for the app, each named in a log line first, also on failure. A remove
   that fails is logged by name (`a migration's container can't be removed`, `a migration's image
   can't be removed`, `a migration's build network can't be removed`) and the answer stands. The
   reaper tries each again, a container or a network once it's past its time limit; remove by hand
   one it still can't.
7. Answers `200` with the exit code alone. Asked again with the same ask id, it gives the first
   answer and runs nothing. A run whose start it asked and whose end it never saw (a start Docker
   failed, a restart of the landlord, or a run past its time limit) is couldn't check for that ask
   id from then on, since it may have run; the reaper removes its container and image once past
   its time limit, and the Warden decides what to do with the work. One that failed before its
   start was asked (the fetch, the build, or the container's create) is tried whole again.
   A build past its time limit is ended by closing its connection to Docker, which cancels it.
   An image with that label and name whose run is neither live nor has a container, such as one
   built just before a restart, is removed by the reaper at start and on each pass after, named
   first in a log line (`removing a migration's image: no run owns it`). An image built before the
   label existed isn't found: remove it by hand.

A member whose footprint names two databases for its one app is refused by Release itself, before
its merge, so no ask is made for either: nothing says yet which of them the app's variables reach.

Its record of each run is in `<state>/migrations/<client>.<ask id>.json`.

## The landlord's settings

| Setting | What it says |
|---|---|
| `SDS_LANDLORD_MIGRATION_CPU_MILLICORES` | The CPU limit on one build, a deploy's or a migration's, and on one run, in millicores; at most 64000 |
| `SDS_LANDLORD_MIGRATION_MEMORY_MIB` | The memory limit on one build, a deploy's or a migration's, and on one run, in MiB; at most 262144 |
| `SDS_LANDLORD_MIGRATION_SECONDS` | The time limit on one build, a deploy's or a migration's, and on one run, each; at most 1800 |

The three are set together or not at all, with no default; one without the others refuses the
start, naming each. Each counts against the client's share (D-155) while a build or a run goes on,
so set limits the client's share holds beside its standing launches and created resources.

## The server's DNS

A build's network reaches no private address, and Docker gives a build no DNS setting of its own, so
the server's Docker must itself ask public DNS servers. Where it asks a private one, a `RUN` step
that fetches anything fails, and the build is refused as failed.

## Checking it

Not yet run against the dev Coolify and Docker. To check: with a test member whose app builds from a
Dockerfile, ask a migration of the test database its variables name twice with the same ask id: the
second reply is the first, one build and one run happened, and no `migration-*` container, network,
or image is left (`docker ps -a --filter name=migration-`,
`docker network ls --filter name=migration-`, `docker images 'migration-*'`). Check too that Coolify gives `internal_db_url` with the database's
uuid as its host, and that a `RUN` step can't reach a private address.

A deploy of an app the landlord builds hasn't run on a real server either, but for one trial of Coolify
4.7.13 running an image that's only on the server, by its tag, forward and back. To check, with a new
test member's app:

- The create's reply, and that Coolify shows no domain of its own making, its health check on,
  and no automatic deploy.
- A first deploy: one `app-build-*` network comes and goes, the app runs the built image's id
  (`docker inspect`), and its running-commit address gives the commit. The address depends on Coolify
  giving the container `SOURCE_COMMIT` from `git_commit_sha`.
- A deploy of a commit that starts and is unhealthy: couldn't check, and the version before goes on
  answering all through it.
- The same deploy again: no build and no restart. The commit before: no build, and the app goes back.
- Coolify gives the image's name back just as the create gave it, and the new tag right after it was named.
  If it doesn't, every deploy is couldn't check.
- The app's setup can be read (`GET /api/v1/applications/{uuid}`), its `health_check_enabled` among it, and
  `docker inspect` gives the container's health as `healthy`. With the check off: couldn't check, and
  nothing changes.
- The same deploy while the first one's deployment still goes on, and a deploy during a restart asked for
  in Coolify: Coolify's list shows the one under way until the old container is gone, and no second start.
- A migration, then the deploy: one build.
- After more than 3 deploys: 3 images are left, and the one that runs is among them. Coolify's own
  cleanup leaves what runs.
- A restart of the landlord in the middle of a build: the same ask again finishes, and no network is
  left.
