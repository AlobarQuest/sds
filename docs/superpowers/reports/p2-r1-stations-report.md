Outcome: done

# Report: R1, the stations: GitHub, the secret store, the toolchain (p2-r1-stations, W-582)

Branch `hq/p2-r1-stations`, from `origin/main` at `89237825`. `origin/main` hadn't moved when I pushed,
so the merge brought in nothing. 17164 tests collected; 135 of them are new. Final commit: the PR's head.

## What I built

- `modules/github/station.py`: `GitHubStation(actor, outbound, repository, read_out, *, timeout)`. It tells
  each of the eight GitHub calls apart by its ask's keys (head with or without a commit, files, locked
  version, same change, put, rollback, branch delete, round's write). The call's own `asked` reads the ask
  strictly, then the station makes one read or write and replies with the call's `reply`.
- `modules/github/repository_token.py`: `RepositoryToken(member, repository, resource, tokens, clock)`. It
  holds the member, its `Repository`, the landlord's name for that repository, the landlord caller
  (`github_token`), and a clock. `token()` asks the landlord for a short-lived token at each call (D-130),
  or gives None.
- `modules/toolchain/station.py`: `ToolchainStation(actor, outbound, repository, *, timeout)`. It answers
  the spec form read through a GitHub reader built with that call's token.
- `modules/secret_store/station.py`: `SecretStoreStation(actor, landlord, *, clock)`. It makes the
  landlord's six asks (deploy, set, start, run, close, remove) through `LandlordCaller`.
- **How each station refuses and acts:**
  - Each station refuses an unknown, malformed, or misaddressed call with `ValueError` before anything is
    sent, so it never replies "passed" (rule 30).
  - A write needs its call to name what it acts on (rule 25). A GitHub write needs the station's member.
  - A reply names something as acted on or deleted only when the act held.
  - With no token, each GitHub and toolchain call replies couldn't check and sends nothing.
- **Asking again (rule 21):** the station asks the same thing again, and the writer's own check acts once:
  - The put checks the expected head; the second ask finds the candidate already there.
  - The rollback writes only at the merged head; the second finds its revert already there.
  - The delete acts only at SDS's commit; the second finds the branch already gone.
  - A second round's write finds the same tree already there.
  - The landlord's contract keys its asks by the launch and step, so a run asked again isn't run again.

## Checks

- On the module tests and pyright, CI's checks rerun locally:
  - `ruff check`: all checks passed.
  - `ruff format --check`: passed.
  - `pyright`: 0 errors, 0 warnings.
  - `pytest tests/modules`: 3266 passed.
- **The full suite locally:** 15974 passed and 1173 errors. Every error is `SDS_TEST_DATABASE isn't set`.
  I created `sds_test_hq_w_582`, but local Postgres only takes password-less connections over its Unix
  socket, and the record's test harness needs a TCP host. I dropped the database again. One test failed:
  `test_make_check.py::test_the_clean_tree_is_passed`, which runs `make check` itself and fails without the
  database. CI, which has a database, is the full run.
- **Reviews:**
  - `/code-review` found one important issue: a launch ask that was neither a clean close nor a clean
    remove went ahead. It also found three nits. I fixed the important one and two nits.
  - `code-standards risk` rated the change high-risk, so I ran `vendor-review` with Claude and Codex.
    agy is off by configuration.
  - Codex's wrong-member finding reproduced: a put whose call named another member went through. I
    fixed it.

## Concerns

- **Repository:** a GitHub ask names no repository, so one GitHub station (or toolchain station) serves
  one member's repository. Because the station is bound to its member, a write for any other member is
  refused, but a read for another member isn't. The repository's owner and name aren't in the
  footprint; only the landlord's name for it is (`MakePart.repository`). R2 has to supply both.
- **Settings:** no `*_SETTINGS` tuple was added. The stations need no instance setting:
  - the repository and the member are footprint facts (build quality 1);
  - the timeouts are passed in, as for the health station;
  - Bitwarden's settings already exist.
- **Bitwarden:** the secret store station doesn't take the Bitwarden adapter, because no stage asks the
  secret store module anything Bitwarden answers. Taking it would be dead code (quality 6).
- **Toolchain:** npm runs through the secret store's run ask, which Make builds from
  `npm.install_command`. The toolchain station answers only the spec form read. No new launch ask was
  needed.
- **The run's command (rule 34):** the secret store station runs whatever command a run ask names, and
  doesn't check it against the allowed commands. Make for Change will need that check.
- **Wrong member at the landlord (Codex, kept as cited):** a deploy or set for another member's resource
  isn't checked by the station. The landlord refuses any name not on this client's list (D-126, rule 12),
  so this risk stays inside one client.
- **Clock:** a clock without a time zone raises at each call rather than at construction. This is a
  wiring fault, and it shows up loudly.

## My calls

- I tell calls apart by the ask's key set. These sets are tested to be distinct. A call's name changes
  with each retry, so it can't be used.
- I tell a close from a remove by the call's names. A remove names its launch to act on and to delete; a
  close names it for neither. A call that does one without the other is refused. Any other call that
  names something to delete is refused too.
- Unknown and malformed asks raise `ValueError` and get no reply, matching the health and running-commit
  stations. The conveyor raises them, so they're never read as passed.
- The GitHub token is asked for at each call and kept nowhere, because it's short-lived.

## Rules followed

- 5, 6, 9, 10, 16, 27, 36: no stage or flow change; the stations serve the existing stages' calls as asked.
- 11: each reply is by the station's module actor, and a station refuses any other kind of actor.
- 12, 18: no instance holds the hosting credential; landlord asks go through `LandlordCaller` only.
- 21: tested as ask-again cases for each GitHub write and each landlord ask.
- 23: the token goes only in Authorization, which is tested. No reply holds a token, a set's value, or
  the landlord credential.
- 25: a write needs its named member, a delete needs its named branch or launch, and a reply's names are
  limited to what the act did. All are tested.
- 28: these stations never write to the record.
- 30: asks are read strictly; anything else is refused before sending, which is tested.
- 34: Make's commands aren't changed. The run's unchecked command is listed under Concerns.
- 35, 37: these belong to the conveyor and are untouched.

## Build qualities

1: one token path (`RepositoryToken`) serves both stations, and replies use the existing call modules. 2:
couldn't check is never read as passed. 3: each station is one class. 4: each station is tested as a
`Station` taken by `Stations`. 5: there are 135 new tests, all of which run. 6: nothing is dead. 7: the
module docstrings name the stations.

## Standards followed

- Code Brain 5: no logging was added, and tests show no secret reaches a reply.
- Code Brain 4: no exception is caught. A missing token is a named couldn't check.
- Code Brain 3: no log lines were added.
- Code Brain 8: refusals use fixed words and never repeat the ask. Tests check this with markers.
- Lint, format, CI, and testing: ruff, pyright, and pytest are as above, with no suppressions added.
- Secrets: only made-up tokens and credentials are used in tests, and no network call is made.
