Outcome: done
# The server kit lists each client's record: fix round 1

This holds all of #323's commits, with `main` merged in, and these changes.

## What I built

- **The landlord's two secrets are placed only once its list is in place,** in a step of their own, `landlord's secrets`, right after `landlord's list`. The step before the record's database, `landlord's files`, makes the launches' folder, joins the client's landlord network, and waits for `/health`. That address needs neither secret, and neither does the command that puts the list in place.
- **A landlord on another client's network is left to that client, before it has a list.** The kit reads whose network it is from the `sds.client` label it gives each network. The run is refused at `landlord's one client`, before it changes anything.
- **The same look comes again once the landlord's container is running,** before it joins a network, since a landlord with no container may have a list on its volume.
- **`record's backups` gives the three answers.** No setting, no buckets file, no bucket for the client, or no credential file is failed, and a run ends with a person's step (exit 4). A buckets file or credential that's there and can't be read is couldn't check (exit 3), and `reason` names it.
- `landlord-backups.md` says the same. #323's report names the repository's `CLAUDE.md` and describes the new behavior alone.

## Checks

- The new tests in `test_one_client.py` failed before the change and pass after it. They stop the first client's run at `landlord's files`, `record's database`, and `landlord's list`. Each time a second client's run is refused and changes nothing, the first's run repeated ends with the record listed, and a further run changes nothing.
- The script that reads the bucket and credential is run as a real process on real files, one test for each way a file is missing or can't be read.
- `make check`: one whole run, `all checks: failed: tests`, with 22,551 of 22,552 tests passed and every other check passed. The one was `tests/record/test_runner_lock.py::test_one_holds_it_at_a_time_and_the_next_takes_it_once_its_let_go`, which this change doesn't touch; its file then passed six times out of six. The whole run wasn't repeated. This report was added after it, and the words and secrets checks passed on it.
- `/code-review`: no bug this change adds. Its three findings are under concerns. `code-standards risk`: `normal`.
- Nothing ran against a real Coolify, Docker, or R2.

## Concerns

- **`server-run.md` needs these lines** (not mine to change), beside those in #323's report: at the top, "When the landlord is on another client's network, or its list holds another client, the kit stops and leaves it alone", and "To go on, finish that client's run, or undo it"; and where it names the steps, the landlord's secrets are placed after its list.
- **Two cases where the kit can't yet tell whose landlord it is before its first change,** both there before this change. Neither gives one client's secrets to another's run to place.
  - A landlord with a list and no container: a second client's run sets its own settings on the landlord's service, then is refused at `landlord's files`. The first client's next run puts them back.
  - A landlord made but not yet on a network, or made anew by Coolify before it has a list: it holds no secret and no list, and a second client's run isn't refused.
  - A mark of the client that lasts from the service's creation would close both. That's a design choice, so I left it for HQ.
- **That lock test can fail on a busy machine** (`src/sds/record/`, not mine). By reading: it takes the lock as soon as the first holder's connection is closed, and PostgreSQL may not have ended that session yet. It should wait for the lock, up to a limit.

## My calls

- I did both of the handoff's choices: the order alone keeps the secrets safe, and only the guard refuses the second run.
- A file that's missing is failed, since it was looked for and isn't there. One that's there and bad, such as one that isn't TOML or a credential of the wrong shape, is couldn't check, as the landlord's own readers call it unreadable.
- A network with no `sds.client` label says nothing about whose landlord it is, such as the one Coolify gives the service.

## Rules followed

- 5, 6, 9, 36: no stage, release, or rollback changes.
- 11, 28: no entry is written, changed, or removed.
- 12, 18: the landlord holds a client's secrets only once its list names that client. Tested.
- 14, 15: one process, from settings alone. Tested.
- 19, 26: no new path or access.
- 20, 32: no setting changed; a buckets file that can't be read gives no bucket.
- 21: a run stopped at each of three points goes on, and a further run changes nothing. Tested.
- 23: both secrets go into files in the container's archive, and no reason holds a value. Tested.
- 30: what the landlord's script answers is checked, and anything unexpected is couldn't check. Tested.
- 33: no image changed.
- 35: the Warden's stop is unchanged.

## Standards followed

- Code Brain 3: JSON lines to stdout, by the kit's own printer.
- Code Brain 4: each caught exception becomes an answer with its reason.
- Code Brain 5: no secret, credential, or body in a line.
- Infra Brain 3: no image tag added.
- Infra Brain 2, 591-593: no secret or token added.
- `STANDARDS.md`: no new suppression comments; tests first.
- The repository's `CLAUDE.md`: areas, three answers compared with `is`, no listed word. No disagreement with a rule.
