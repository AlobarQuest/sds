Outcome: done

# The server puts a replaced container's files back

Confirmed at `main` first: a test that expects a put-back timer after a run of the kit failed there.

## Built
- **The pass** (`put_back.py`, `kit_put_back.py`): puts back the files and network joins a replaced instance, landlord, or Change Manager lacks, and restarts only for a file read at start. It never creates, deploys, resizes, or issues. Bitwarden is asked only for what's missing.
- **The timer** (`kit_timer.py`): a systemd service and timer the kit installs, each minute by default. `--pause` and `--resume` hold it. `kit.py --check` reports the timer, a pause, and the last pass.
- **One lock** (`kit_lock.py`): the pass gives way; a run of the kit waits up to 180 s. A pass ends at 120 s.
- **The Warden's stop** (`kit_stop.py`, `wardens_stop.py`): one root-only file for each client, and a `stop` and a `clear` command.
- **Backups' credentials** (`kit_backups.py`): `[backups.client]` and `[backups.landlord]`; the kit writes the buckets file and places both credentials.
- **Optional settings:** `put_back_every`, two heartbeat addresses, and `landlord_credential`. The pages and the example say how each works.

## Checks
- `make check`: ended `all checks: passed`, 23,034 tests collected and passed, on the last commit before this line was filled in. An earlier run failed on one of my tests, which was in the wrong file; I moved it.
- Tests replace each of the three containers and find it running with everything back, and cover each case under "Done means".
- `/code-review` (high): 6 findings, all fixed. My own second read: 2 more, fixed.
- `code-standards risk`: `high-risk` (secrets), so `vendor-review` ran: Claude and Codex finished, agy off by configuration. 3 findings, all reproduced by failing tests, then fixed. It wasn't run again after those fixes, the merge of `main`, or the last edits to the settings example and pages.
- Nothing ran against real systemd, Docker, Coolify, or Bitwarden: fakes only.

## Concerns
- **The instance's landlord credential.** The landlord keeps only its hash. With `secrets.landlord_credential` left out, the default, a pass reports the credential missing and a run of the kit issues a new one.
- **An upgraded server starts stopped.** It has no switch file yet, and a missing one is a stop, so a person clears each client once after the first run.
- Two pages outside my list changed, `dev-coolify-run.md` and `dev-coolify-secrets-and-settings.md`: their old command for the stop writes the container alone, which the pass would set back.
- `src/sds/checks/word_exceptions.toml` has one new entry, for a systemd setting's name.
- The standards section covers neither systemd nor file locks.

## My calls
- The optional secrets are in the landlord's Bitwarden project, which no client's instance can read.
- The pause and the last pass's answer are for the whole server, since it has one timer.
- `wardens_stop.py` takes a client's name, not a settings file, so a bad file never holds up a stop.
- A stop that can't be kept on the server still goes into the container, and says so.
- When Docker can't read the container's stop, neither place changes, and the instance is given nothing.
- A pass uses Docker's ID for a container it checked, so another that takes the name gets nothing.
- A landlord with no list is left alone: it may be waiting for a restore.
- Change Manager is found by its pinned image on the client's network, since asking Coolify takes its token.
- A paused or locked pass exits 3. A heartbeat with no ID isn't reported by the pass; the kit says it.
- With a bucket and no IDs, a credential a person placed keeps its path.

## Rules followed
- **5, 6, 10, 27, 36:** don't apply: no work moves through a stage, and nothing is accepted or rolled back.
- **9:** a pass changes no image or setting, so it puts no new behavior live.
- **11, 28:** nothing is written to the record; the server's log says what each pass did.
- **12:** only this client's containers are given its secrets; another client's is refused.
- **14, 15:** all differences are settings; the kit installs everything, and a second run changes nothing.
- **18:** the hosting token goes to the landlord alone, and the pass never calls Coolify.
- **19:** no network is added; each join is the kit's own.
- **20:** each new setting is read at the start, and a bad one is refused by name.
- **21:** time limits on the pass, its asks, and its locks; a second pass changes nothing; an interrupted restart or timer install is finished by the next.
- **23:** no secret reaches an argument, a log, an error, or an environment variable; a test looks for each.
- **25:** the pass touches only the containers its settings name, and deletes nothing.
- **26:** the timer's files are root's; the stop's file is root's alone; secrets are mode 0400.
- **30:** Docker's replies, Bitwarden's values, and the files read back are checked before use.
- **32:** the interval is held to 30 to 900 s; an unreadable setting refuses.
- **33:** a container of any other image than the pinned one is left alone.
- **35:** the stricter of the two places holds, anything unknown is a stop, and only a person's `clear` clears.

## Standards followed
- **Code Brain 3:** one JSON line for each pass and command, to stdout.
- **Code Brain 4:** each caught error is reported, or its comment says why not.
- **Code Brain 5:** lines hold names and reasons, never a value.
- **Infra Brain 3:** every image is by digest.
- **Infra Brain 2, 591-593:** the example holds made-up IDs only; the secrets check passed.
- **STANDARDS.md and CLAUDE.md:** followed; no new suppression comment.

Outcome: done
