Outcome: done

# R3a landed on current main (`p2-r3a-landlord-server-2`)

This piece builds nothing new. It merges W-584's R3a branch (`hq/p2-r3a-landlord-server`, head `d69069b`, PR #227)
with current `main` and supersedes #227. W-584's report follows below, unchanged except for its title and outcome line.

## What I merged
- I merged `origin/hq/p2-r3a-landlord-server` (`d69069b`) into this branch, which started at `main` `c71aa92`.
- I merged `origin/main` at `b0cc73e` (#229, R5), which landed while this piece ran. Both were plain merges: no rebase, no force push.

## Conflicts and how I resolved them
- `src/sds/checks/area_check.py`, import lines (the only textual conflict). Main's side (R4) imports
  `DOCKERFILE, IMAGES_DIRECTORY` from the image pins check; R3a's side imports `CouldntCheckError`. I kept both imports.
- In the same file, `_in_an_area` merged cleanly. It keeps R4's `images/<name>/Dockerfile` rule and uses R3a's
  `_area_of` in place of the old loop. The two give the same answer for `src/sds` and `tests`.
- R3a's check that no other area imports `sds.landlord` is kept, relative forms included. A Dockerfile under `images/`
  has no area and isn't Python, so that check doesn't read it.
- `tests/checks/test_area_check.py` and `src/sds/checks/areas.py` auto-merged. R4's image tests and Change Manager's
  area entry are kept, next to R3a's landlord entry and import tests.
- `pyproject.toml` and `uv.lock`: `cryptography==49.0.0` has been on `main` since #29, so R3a adds no dependency.
  `uv lock --check` passes, so I didn't re-lock.
- Diff against `main` (`b0cc73e`): the same 34 files as R3a's diff. All but the two area-check files are byte-identical
  to R3a's head.

## Test counts
- Locally, `make check` on the final merge:
  - Every static check passed: areas (1397 files), words, secrets, secret files, pins, image pins, exception text,
    and 0 recorded failures.
  - `tests`: 17,855 collected, 16,680 passed. 1,174 tests failed in setup with `fe_sendauth: no password supplied`:
    this machine's Postgres trusts only `devon` over TCP, and the tests log in as roles they make without a password.
    The last failure is `test_make_check`, which expects `tests` to pass and fails because of those.
  - Every test in `tests/landlord` (188) and `tests/checks` passed.
- CI `make check` on the merge (run 49678502963): **all checks: passed**, with 17,855 tests collected and 17,855
  passed. Both image builds passed.

## Concerns (this piece)
- I didn't change the shared Postgres's authentication to get the database tests passing locally. I left local test
  database `sds_test_hq_w_589` in place, as earlier workers did.

---

# W-584's report: R3a, the landlord's server

## What I built
- A new area, `src/sds/landlord/` ("The landlord", `apart=True` in `areas.py`). The area check now refuses an import of `sds.landlord` from any other area, including relative imports.
- The server (`server.py`) uses the standard library's `ThreadingHTTPServer`. It has `GET /health` and `GET /version` (the commit in the running-commit module's `COMMIT_FIELD`), a 64 KiB body cap (413), strict JSON (400), and one JSON log line for each request. A 500 is logged by its error type only. Only an ask's own answer has a body.
- Who is asking (`credentials.py`): a SHA-256 for each client, compared in constant time across every client. An unknown or malformed credential gets 401 with no body. Duplicate hashes, or a hashes file that can't be read, give 503.
- The credential tool (`issue_credential.py`) issues a credential and rotates one client's alone. It writes the value with mode 0600 and O_EXCL, stores only the hash, and holds a lock across the read and the replace.
- The client's list (`clients.py`) is TOML, read at each ask. A name may appear only once across the whole file.
- The three asks (`asks.py`) go through the `TokenIssuer` and `Hosting` interfaces (`vendors.py`):
  - `github_app.py`: RS256 JWT, the key read where it's placed at each ask, one repository, the least permissions. Every field of the reply is checked.
  - `coolify.py`: a deploy is a PATCH of `git_commit_sha` then `GET /deploy?uuid=`, and one app's deploys take turns. A set is a bulk PATCH of `envs` (an upsert).
  - A vendor failure gets 503 with no body.
- `json_object.list_from` reads a JSON array strictly, using the same guards as `object_from`.

**Settings the server reads** (from its environment):
- `SDS_LANDLORD_PORT`: defaults to 8080.
- `SDS_LANDLORD_COMMIT`: the build argument, 40 hex characters.
- `SDS_LANDLORD_CLIENTS`: the TOML list.
- `SDS_LANDLORD_CREDENTIAL_HASHES`: the JSON hashes file. Its `.lock` sits beside it.
- `SDS_LANDLORD_GITHUB_APP_ID`.
- `SDS_LANDLORD_GITHUB_APP_KEY_FILE`: placed file.
- `SDS_LANDLORD_COOLIFY_HOST`.
- `SDS_LANDLORD_COOLIFY_TOKEN_FILE`: placed file.

Paths must be absolute. Bad settings are refused at start, naming each setting and never its value (exit 2).

## Checks
- CI `make check` on commit `1ca809e`: **all checks: passed**, 17699 tests collected, 17699 passed, 0 recorded failures.
- `tests/landlord`: 188 pass. Each ask is driven over a real local socket with fakes.
- Locally, everything passed except tests that need `SDS_TEST_DATABASE`. I didn't touch the shared Postgres.
- `code-standards risk`: high-risk (secrets).
- `/code-review` found 7 issues. I fixed 6; the 7th (a concurrent-connection cap) is a concern below.
- `vendor-review` (Claude and Codex; agy off by configuration):
  - Duplicate hashes: reproduced and fixed.
  - Concurrent rotation losing a hash: reproduced and fixed.
  - Two Coolify findings: cited, not reproducible offline. Both are concerns below.

## Concerns
- These Coolify behaviours are unverified on a live Coolify:
  - Whether a queued deploy captures `git_commit_sha` when it's queued or when it runs.
  - Whether `PATCH /envs/bulk` creates a missing key.
  - Whether `GET /deploy` is still accepted (the docs now show POST).
  
  If any of these is wrong, the ask fails closed as 503. R6 should verify them on the dev Coolify.
- A delayed retry of an older deploy re-pins the older commit. The landlord can't tell the two apart, so the caller must never retry an older commit after a newer one, the same rule `landlord_set` states for values.
- The placed App key must have no trailing newline (`placed_file` refuses whitespace around a value) and be at most 4096 bytes.
- There is no cap on concurrent connections; there is a 30 s timeout on each read. I'm relying on the shared proxy for this; R4 and R6 should confirm it.
- I edited `tests/identity_and_secrets/landlord/test_rule_26.py`, another area's test: it now lists `landlord/` as a home that reads placed values. W-581 may touch nearby code.
- Handoff item 5 asked for a `ci.yml` and a `Makefile`. The repository's own `check.yml` and `Makefile` already run lint, types, and tests and print the collected count, so I added neither (CLAUDE.md: those are owned here).

## Calls
- Hashes live in a separate JSON file, not in the TOML list: the tool can rewrite it atomically, and the standard library has no TOML writer.
- Each repository on the list records its GitHub `installation` id, so no extra lookup call is needed.
- A name of the wrong kind (an app name sent to the github-token ask) gets the one refusal (403).
- The server checks the credential before it reads the body; the order is 401, then 400/413, then 403, then 503.
- `/version` imports the running-commit module's `COMMIT_FIELD`, so the field's name keeps its one home.
- The credential file is 0600 as the handoff says. The tool refuses to overwrite an existing file.
- A method with no handler answers 501 with no body.

## Rules followed
- 5, 6, 9, 10, 11, 27, 28, 34, 35, 36, 37: don't apply. The landlord is outside the flow, keeps no record, and runs no model.
- 12: `test_rule_12`. Rotating one client's credential leaves the others' working.
- 18: `test_rule_18`. A name not on the asking client's own list gets the one refusal, with no vendor call. The list is read at each ask, and the client's claims are never read.
- 21: `test_rule_21`. Each ask asked again gives the same answer. The set is an upsert, and the last value stands.
- 23: `test_rule_23`. No log line holds the credential, the App key, the JWT, the Coolify token, a GitHub token, or a set value, whether the vendor answers, fails, or echoes what it got.
- 25: `test_rule_25`. A token covers one repository with the least permissions; Coolify calls reach the named app only.
- 30: `test_rule_30`. Malformed bodies get 400; a GitHub or Coolify reply outside its contract gets 503 and never a success.

## Build qualities
1. Each fact has one home: contract constants are imported from the caller's files, and `COMMIT_FIELD` and `RESOURCE_NAME` are reused.
2. Couldn't check (503) is never reported as success.
3. Each file has one job and is small.
4. The caller's own `*_answer_from` functions check the server's replies in tests.
5. The tests run in CI.
6. Nothing dead is left.
7. The docstrings say what the code does.
8. The area check enforces the import refusal.

## Standards followed
- Code Brain 5: no secret, header, or body is logged; error text is never logged.
- Code Brain 4: every caught exception carries a "Not swallowed" justification and is logged or answered.
- Code Brain 3: JSON log lines go to stdout (`logs.py`).
- Infra Brain 2, 591–593: no secret in the repository. Keys and tokens are generated in tests, and the secrets check passes over the history.
- Infra Brain 3: no image in this piece.
- Infra Brain 211: PR against `main`.
- Infra Brain 212: TLS ends at the shared proxy (HQ's call).
- Roads (linting, CI gate, testing): ruff, pyright, and pytest run through `make check` in CI.
