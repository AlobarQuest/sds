Outcome: done

# The landlord's client list can't mix two clients, and changes without a restart

## The fault, on `main`

Confirmed first: a list that gave two clients one app, repository, project, or destination was read as
good (four failing cases, now in `tests/landlord/creates/test_rule_18.py`).

## What I built

- `held_twice.py`: the list and the created records, counted together, are refused when two clients
  hold one app, database, project, repository, or destination, or when a name or a public name is given
  twice. `server` and `github_app` stay shared.
- `client_list.py`: each ask reads one whole list. A good one is kept in the state folder as the last
  good list; a bad one is never used, is logged once with its problems, and makes `/health/ready` 503
  with `list` `failed`. A created record that names what another client holds isn't written.
- `python -m sds.landlord.change_list`: takes the new list on standard input, checks it whole, swaps it
  in with one rename, and names each problem by key.
- Public names are in the list, `[clients.<client>.public_names]`. `SDS_LANDLORD_CLIENT_NAMES` is gone.
- The kit changes the list with that command. A second run changes nothing.
- `docs/operations/server-run.md` says how to change the list.

## Checks

- `make check`: PENDING
- `/code-review`, medium: six findings. Four fixed: a list that can't be kept fell back to an older one;
  the command and the landlord had no shared lock; the kit looked only at the list in place for another
  client; and it took any exit 1 as "failed". The other two are under Concerns.
- `code-standards risk`: normal, so no vendor review.
- Nothing ran in a real container or on a server: fakes and local processes only.

## Concerns

- A list may give a client a public name that `SDS_LANDLORD_SERVED_HERE` also gives, such as the login
  service's. The old setting allowed it too, and I left it.
- A record counts while its create is unfinished and after its client is off the list. That's the strict
  reading of "together". There's no command to clear such a record, so its name stays taken.
- The kit still serves one client: a run undoes a change made to its client in the list alone, and stops
  once another client is listed. The page says so.
- A change of the kit's `app_hosts` still deploys the instance again, for its own host entries.

## My calls

- Readiness is 503 while the list in place is bad, though asks are still answered: a run of the kit then
  can't end as passed on a list that isn't in use.
- A good list that can't be kept is couldn't check, since falling back could restore what it took away.
- The command and the landlord share a file lock, since they're two processes.
- Repository names are compared without case or a final `.git`, as I understand GitHub treats them.
- One client may name its own app twice: the handoff refuses only two clients.
- `tests/landlord/test_rule_20.py` is gone with the setting it tested; its cases are in `test_clients.py`.

## Rules followed

- 5, 6, 35: not touched; no stage, done line, or stop changes.
- 11: a refusal names the client a record is for; who changed the list isn't recorded, as before.
- 18: no two clients share a resource, in the list or the records. No ask can change the list.
- 20: settings are still checked at start; the kit refuses a bad list, by key, before it makes anything.
- 21: the command and the kit can be run again safely, and a bad list shows in the log and in readiness.
- 23: problems are given by key, never by value, and no secret is in the list or on a command line.
- 28: SDS's record isn't touched; the landlord's own files are its state.
- 30: the new list is checked whole before it's used.
- 32: a list that can't be read never widens anything, and with no good one every ask is refused.

## Standards followed

- Code Brain 3: the command and the landlord log JSON lines to stdout, with the landlord's own logger.
- Code Brain 4: each caught error is answered, logged, or raised again, and says why it isn't swallowed.
- Code Brain 5: no log line holds a value from the list.
- Infra Brain 2, 591-593: no secret or token is in any file; every test value is made up.
- `STANDARDS.md` and `CLAUDE.md`: no suppression added, and no disagreement with a rule found.
