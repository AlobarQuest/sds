# The landlord's migration runs

How to turn on the landlord's migrate ask (D-172, D-173, `src/sds/landlord/migrations.py`). Until
its three settings are set, every migrate ask is couldn't check, and nothing is built or run.

## What the landlord does

An instance's Release asks `POST /v1/migrate` with
`{"app": "<app name>", "resource": "<database name>", "command": "migrate", "commit": "<40 hex>",
"ask_id": "<id>"}`, after the merge and before the deploy. The landlord:

1. Picks the app and the database from that client's own list, and refuses either one not on it.
   It reads the app's source from Coolify (`GET /api/v1/applications/{uuid}`: its `git_repository`,
   `base_directory`, and `dockerfile_location`, for an app whose build pack is `dockerfile`), and
   refuses a repository not on the client's list.
   It refuses a commit that isn't on the app's branch, `{"refused": "commit_not_on_branch"}`: it
   reads the branch from Coolify (the app's `git_branch`) and asks GitHub's compare of the branch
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
5. Runs the command once from the image, with the variables it compared in step 1 as its
   environment, on the client's apps network, within the limits. Neither the variables nor the
   run's output is logged or replied, and the container's log driver is `none`, so Docker keeps none.
6. Removes the container and the image, each named in a log line first, also on failure. A remove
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
| `SDS_LANDLORD_MIGRATION_CPU_MILLICORES` | The CPU limit on one build and on one run, in millicores; at most 64000 |
| `SDS_LANDLORD_MIGRATION_MEMORY_MIB` | The memory limit on one build and on one run, in MiB; at most 262144 |
| `SDS_LANDLORD_MIGRATION_SECONDS` | The time limit on one build and on one run, each; at most 1800 |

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
