Outcome: done

# Build report: the secret store's Bitwarden adapter, read only

PR: https://github.com/AlobarQuest/sds/pull/27 (branch `hq/p2-s4-bitwarden-adapter`, from `origin/main` at `f92d17c`).
Not merged.

## What I built

- **`src/sds/modules/bitwarden/store.py`: `BitwardenStore`, a `SecretStore` for one client.** It's built from the
  `Client`, the organization ID, a map from each secret's name to its Bitwarden ID, the access token as a `SecretValue`,
  the API and identity servers' addresses, and an injected SDK factory (`sdk=`, the real one by default). Each part is
  checked when the store is built, and a bad part is refused by naming it, never its value:
  - IDs must match `[0-9a-f]{8}-…-[0-9a-f]{12}`.
  - Names must pass `is_a_name`.
  - Addresses must be `https://` with a host name (lowercase DNS labels), and no user, query, fragment, space, control
    character, or backslash. `urlsplit` drops or reads some of those characters another way, so the SDK could
    otherwise be handed text that was never checked.
  - The map is copied into a read-only mapping.
- **`look_up(name)` gives the store's three answers:**
  - *The value*, as a `SecretValue`.
  - *Not there*: the map doesn't name the name (Bitwarden is never asked), or the SDK raised Bitwarden's own 404.
  - *Couldn't check*, with a reason, for everything else: the SDK can't be built, the login raises or its reply isn't a
    successful login, the read raises anything but that 404, the reply isn't the SDK's documented shape, or the reply
    is for another ID, in another organization, or has an empty value or a value with space around it.

  A reason names only the error's type and the case, and passes through `scrub` with the token.
- **Login.** The store logs in at the first read that needs Bitwarden, with no state file. It keeps that session until a
  read fails; the next read then logs in again. A lock makes reads at once share one login. Each read makes one attempt
  and no retries.
- **`src/sds/modules/bitwarden/replies.py`: the reply checks (rule 30).** `is_not_found` accepts only a bare `Exception`
  whose text is `Received error message from server: [404 Not Found] ` followed by a JSON body whose `message` is
  `Resource not found.`. That's the format at `bitwarden-core` 3.0.0 `src/error.rs` line 25, and the body is Bitwarden
  server's `ExceptionHandlerFilterAttribute`. A 404 from anything else, such as a wrong address, is couldn't check.
  `login_worked` and `value_in` check each field used by its type and value.
- **`src/sds/modules/bitwarden/sdk.py`: the SDK seam.** `Sdk` is a `Protocol` with `login(access_token)` and
  `get(secret_id)`. `RealSdk` wraps `bitwarden_sdk.BitwardenClient` and makes only those two calls. `real_sdk(api,
  identity)` is the one function that builds the real client, and `settings_for` sets only `api_url` and
  `identity_url`.
- **`bitwarden-sdk==2.1.0`** is in `[project] dependencies` with an exact pin, and `uv.lock` is updated. It brings in one
  transitive dependency, `python-dateutil`, which resolved to 4.0.0.
- **The Modules statement** (`src/sds/modules/__init__.py`) adds what the Bitwarden store takes in and gives out.
- **The outbound guard's sentence** (`outbound.py`, docstring line 1) now reads: "one way out for a request that may hold
  a credential, except the Bitwarden module's SDK, which makes its own". Nothing else in `src/sds/identity_and_secrets/`
  changed.

### SDK facts, from its source

- **No state file means nothing is written to disk.** `bitwarden_sdk/schemas.py` lines 335-336 leave `stateFile` out of
  the command when it's `None`. In `bitwarden-core` 3.0.0, the login reads a state file only inside
  `if let Some(state_file)` (`src/auth/login/access_token.rs` lines 31-32) and writes one only inside the same guard
  (lines 79-82). Renewing the session writes one only under `Some(state_file)` (`src/auth/renew.rs` line 72). `RealSdk.login` passes only the token, and
  `test_rule_25_the_real_sdk_is_sent_only_the_login_and_one_read` checks the exact command the real SDK class builds:
  `{"loginAccessToken": {"accessToken": …}}`, with no `stateFile`.
- **Read access is enough.** `SecretsClient.get` is "Requires … read access to the project containing the secret"
  (its docstring). The core's `get_secret` (`bitwarden-sm` 3.0.0, `src/secrets/get.rs`) makes one
  `secrets_api().get(id)` call.
- **Settings.** `ClientSettings` in the core is `#[serde(default, deny_unknown_fields)]`
  (`src/client/client_settings.rs`), so a dict holding only `apiUrl` and `identityUrl` parses, with the other fields
  at their defaults. The JSON client falls back to bitwarden.com's servers when settings don't parse
  (`bitwarden-json/src/client.rs`, `parse_settings`, at tag `python-v2.1.0`). That's why only the two addresses are
  set, and `test_the_settings_hold_only_the_two_addresses` checks the dict exactly.
- **Types.** The SDK ships no `py.typed`, and its own annotation (`state_file: str = None`) stops its client from matching
  a `Protocol`. I wrapped it in `RealSdk` instead of matching the SDK to the protocol, so pyright passes with no
  suppression comment. The test conftest uses a `dict[str, Any]` to pass parts of the wrong type on purpose.

## Version 1

Read at orchestrator `origin/main`, `src/rotation_worker/secret_store.py` (`BwsStore`).

- **Kept:** the login with no state file, for its reason (ADR-0055 amendment 1: a cached session can outlive a revoked
  token), cited in `sdk.py`. Kept too: the SDK reached in-process, never the `bws` CLI, so no value is on a command line.
- **Default server addresses:** version 1 used the SDK's defaults, bitwarden.com's API and identity servers
  (`https://api.bitwarden.com` and `https://identity.bitwarden.com`). Here the addresses aren't defaulted: the caller
  must give both, since they're what confine the SDK.
- **Not kept:**
  - The retry on 429 and 5xx. The handoff says one attempt.
  - `read_key`'s stripping of a padded value. Here a value with space around it is couldn't check, since a
    `SecretValue` refuses one.
  - `find`, `create`, `write`, `delete`, `revised`, and the list call. This piece is read only.
  - `StoreError` text holding the SDK's message, scrubbed. Here a reason never holds SDK text.
- **Detail rule 231** (D-24 standing, SH-81: every lane token keeps a keeper copy in BWS `Rotation / Keepers`, readable
  by the executor's root identity) **belongs to a later piece.** It's about rotation's keepers, which are written and
  read by the rotation flow. This adapter is read only, and map question 7 (writing) is open. The piece that builds
  rotation inside an instance (rules 12 and 16, step 6) decides whether an instance keeps keepers in its own client's
  project. SH-81's concern, that root reach widened, argues for scoping each instance's token to its client's project.
  The model already does that.

## Tests and checks

- **`make check`, locally**, with `SDS_TEST_DATABASE` naming `sds_test_hq_w_383` (which I created and left in place, as
  earlier workers did). On `850793b`: `all checks: passed`, with lint, format, types, tests, areas, words, and secrets
  passed. `tests: passed (3017 tests collected, 3016 passed)`, and the one listed failure is rule 2's recorded test. On
  `067ac32` with this report (the review fixes): `all checks: passed`, `tests: passed (3026 tests collected, 3025
  passed)`, words and secrets passed.
  On `a15d6ce` (run IDs built at run time, the real-SDK log test, and the lock test): `all checks: passed`,
  `tests: passed (3027 tests collected, 3026 passed)`.
- **An earlier run without `SDS_TEST_DATABASE`** gave errors in setup for the record's tests. It also found a Ruff B018
  (fixed) and the word "carry" twice (reworded to "hold"). I added no word exception.
- **Collected tests:** 2958 before; 3027 after (69 in `tests/modules/bitwarden/`).
- **CI** on `850793b`: `make check` passed (run 46696996015), and its log shows `+ bitwarden-sdk==2.1.0` installed from
  the downloaded wheel (3.4 MiB, manylinux x86_64). CI on `4ec7aee`, the head commit before this line: `all checks:
  passed` (run 46703341467), with `+ bitwarden-sdk==2.1.0` installed. CI tested the branch merged with `main`, which
  had gained sds #26 (`2cf45a4`), so it collected 3205 tests (3204 passed, plus rule 2's listed test). The branch
  merges with `main` without conflict.
- **Mutations.** Each ran on a copy of the tree under `/tmp`, with the copy's `src` first on the path (I confirmed
  the copy's `store.py` was the one imported). An unchanged control copy passed every test: 59 for mutations 1 to 5,
  and 69 for the rerun of mutation 6. Mutations 7 to 9 ran on the 68-test tree, with no control on a copy;
  `make check` on that tree passed.

| # | Mutation | Result |
|---|---|---|
| 1 | The reply's ID isn't checked | `test_rule_30_a_read_reply_that_doesnt_check_out_couldnt_check[another secret]` fails |
| 2 | The SDK's exception text goes into the reason | `test_rule_23_the_sdks_text_never_reaches_a_reason[get]` and `test_a_read_that_fails_is_made_once` fail |
| 3 | A missing name (Bitwarden's 404) is read as couldn't check | `test_rule_30_bitwardens_404_for_the_id_is_not_there` fails |
| 4 | A state file is passed to the login | `test_rule_25_the_real_sdk_is_sent_only_the_login_and_one_read` fails |
| 5 | The organization isn't checked | `test_rule_30_…[another organization]` fails |
| 6 | No lock around the login | `test_reads_at_once_on_a_new_store_log_in_once` fails. The test asserts that a second read waits while the first login is held, so it fails by its own assertion, not by timing |
| 7 | A failed read keeps the session | `test_a_failed_read_drops_the_session_so_the_next_read_logs_in_again` fails |
| 8 | The character check lets a backslash through | All pass: the host-name check refuses a backslash too, so it's refused twice |
| 9 | No character check on an address | Three address cases fail (leading space, line end, tab) |

## Files changed

- `pyproject.toml`, `uv.lock`
- `src/sds/identity_and_secrets/outbound.py` (one sentence)
- `src/sds/modules/__init__.py` (the statement)
- `src/sds/modules/bitwarden/__init__.py`, `replies.py`, `sdk.py`, `store.py`
- `tests/modules/bitwarden/conftest.py`, `test_rule_12.py`, `test_rule_13.py`, `test_rule_23.py`, `test_rule_25.py`,
  `test_rule_30.py`, `test_sdk.py`, `test_store.py`
- This report

No file that the other open PR (sds #26) changes is touched.

## Self-review

- **`/code-review` (high)** gave six findings. I fixed three:
  - A session kept for the store's life never recovered from a failed read. A failed read now drops it.
  - An address with a backslash, a space, or a line end passed `urlsplit`'s checks but was handed to the SDK as given.
    Those characters are now refused, and the host must be a DNS name.
  - Reads at once on a new store could each log in. A lock now makes them share one login.

  The other three are under concerns: the padded value, the 404 text, and an import check.
- **`code-standards risk`:** `high-risk` (secrets: `outbound.py`), so I ran **`vendor-review`** in
  `/tmp/vendor-review-y0z982h9`. Two of two seats succeeded: Claude and Codex. agy is off by configuration. Codex
  approved with no findings. Claude's one finding, kept and `cited`, is the first concern in the following section. It
  can't be reproduced locally: it's Bitwarden server behavior, and a test may not reach Bitwarden. Nothing was dropped.
- Nothing logs. The token is read through `reveal()` at one place: the SDK login call in `store.py`.

## Concerns

- **A 404 also means the token can't read the secret.** Bitwarden's `SecretsController.GetAsync` throws `NotFoundException`
  both for a missing secret and for one the machine account can't read. So a missing access grant reads as not there,
  not as couldn't check. The call gives no way to tell the two apart. I followed the handoff ("Bitwarden says the ID
  doesn't exist") and stated it in `replies.py` and the Modules statement. HQ might want a caller to treat not there
  from this store as "absent or not granted".
- **The organization check doesn't separate clients.** Every client's project is in the Warden's one organization, so a
  reply for another client's secret passes the organization check. What keeps the clients apart is Bitwarden's
  scoping of each client's token to its project. The reply also has `project_id`, but the handoff doesn't name a
  project ID as a part. Adding that part, and a check of it, would give rule 12 a check on SDS's side.
- **Not there depends on the SDK's error text.** It's pinned at `==2.1.0`, but no test sees the real SDK's 404 text:
  producing it would need a fake Bitwarden that completes an encrypted login. A rewording in a later SDK would turn
  not there into couldn't check, the safe direction. Anyone bumping the pin needs to recheck `error.rs`.
- **A padded value is couldn't check.** A value with space around it, such as a PEM key ending in a newline, can never be
  read, because `SecretValue` refuses one. Version 1 stripped it for App keys. The secret inventory (ORC-021) decides
  whether any secret needs that.
- **No machine check confines the SDK to this module.** Nothing stops another module from importing `bitwarden_sdk` and
  sending outside the outbound guard. An import check belongs in `src/sds/checks/`, which this piece may not touch.
- **`python-dateutil` resolved to 4.0.0**, released 2026-11-01. Version 1 runs 2.9.0.post0. The SDK's date parsing works
  with it (I parsed a reply's dates), and the lock pins it by hash.
- **The SDK logs its token request.** `bitwarden-core` 3.0.0 `src/auth/api/request/access_token_request.rs` line 24 runs
  `debug!(?obj, "initializing")` on a struct holding the token's client secret, through `tracing`. `bitwarden-py`
  forwards the Rust `log` crate to Python (`pyo3_log::try_init()`), but not `tracing`'s events in this build. I
  measured it: with Python logging at level 1, a real login with a made-up token against `https://127.0.0.1:9`
  gave one Python record (reqwest's "starting new connection"), holding no part of the token.
  `test_rule_23_the_real_sdk_logs_no_part_of_the_token_and_goes_only_to_its_address` runs that in a new process, and
  checks that the login went to the given address. A later SDK built with `tracing`'s `log` feature would send that
  debug line to Python, and that test would then fail. Anyone bumping the pin must keep it.
- **No timeout.** The store sets none, and `bitwarden-core` 3.0.0's source sets none (`grep timeout` over `src/` finds
  nothing). The lock is held across the login, so one hung login holds every read on that store. Rule 21's time limit
  belongs to the stage that calls the store. If that stage can't stop a hung call, the instance's wiring needs a
  timeout around reads.
- **A failed read drops the session.** The next read then makes a login and a read. Version 1 saw Bitwarden answer
  bursts with 429. A 429 or 5xx now costs one login more on the next read, and the SDK renews its own session
  (`src/auth/renew.rs`), so the drop is needed only for a session that can't renew. I chose recovery over the extra
  login; HQ can narrow the drop to errors that aren't a 429 or 5xx.
- **Rule 13 has no row in the handoff's rules table.** The table comes from `sds-hq rules` for these stages and
  touches. Rule 13 ("a model never holds a secret; the module that needs a credential holds it") is named in the
  handoff's rule-test list, and I took its text from `MODEL-FOR-AGENTS.md`.
- **A download named the project.** To read the SDK's Rust core, I downloaded `bitwarden-sm` and `bitwarden-core` 3.0.0
  from crates.io with the User-Agent `sds-build-check`, which names this project. The files are in `/tmp/w383-sdk/`.
- **The UUID shape is in two places:** alert-hub's `ALERT_ID` and this module's `UUID_HEX`. A shared home would be
  outside this piece's files.
- **Small choices the model leaves open:**
  - The login is lazy, at the first read that needs Bitwarden.
  - A failed read drops the session.
  - An empty map is allowed.
  - Two names may map to one ID.
  - The token's shape isn't checked at build: the SDK's login refuses a malformed one, and that gives couldn't check.
  - `look_up` answers not there for a name not in the map without checking its shape; `read` checks it first.

## Rules followed

- **5 (the flow runs one way):** doesn't apply. The store returns answers and drives no stage.
- **6 (every stage is accounted for):** doesn't apply. No stage records here.
- **9, 10, 16, 27, 34, 36, 37:** don't apply. They cover rollback, acceptance, checking a hand step, the fingerprint
  match, Make and Verify, holds, and a model's budget, and the store does none of these. Rule 16's check that a rotated
  secret works belongs to step 6.
- **11 (the record names who acted):** doesn't apply. The store writes nothing to the record.
- **12 (an instance holds only its own client's secrets):** the store serves one client, and `read` refuses another
  client's name before the SDK is built or asked. `test_rule_12_another_clients_name_is_refused_before_bitwarden_is_asked`
  and `test_rule_12_the_store_answers_only_for_the_client_it_was_built_for` hold this. Left for step 6, when an instance
  exists: one client's secrets rotated alone, and all clients'.
- **13 (a model never holds a secret; the module that needs it holds it):** the token is held only by the store, and goes
  only into the SDK's login. No answer, read call, or `repr` holds it, nor its fingerprint.
  `test_rule_13_the_token_goes_only_into_the_sdks_login` and `test_rule_13_nothing_the_store_gives_out_holds_the_token`
  hold this. Left for the Make area: that a model at Make is never given a `SecretValue`.
- **14, 15, 18, 19:** don't apply here. The adapter takes its client's parts as given, and a client-specific need is a
  setting, not code. Rule 15 (where the token comes from) is the instance-creation process's.
- **21 (work never waits silently; retries are safe):** one attempt per read, with no retries, as the handoff says. A read
  is safe to repeat. Time limits belong to the stage that calls the store; the store sets no timeout (see concerns).
- **23 (a secret goes from the store to what uses it):** the value comes back as a `SecretValue`, and the token and the
  SDK's text never reach a reason, an exception, a `repr`, or a log, and the real SDK logs no part of the token to
  Python. `test_rule_23_*` (five tests, six cases) hold this. Left for the record and instance areas: that an answer's value never reaches the record or a log.
- **25 (a module acts only on what its work names):** only the login and the read of the ID the map names are made, and a
  name the map doesn't hold asks Bitwarden nothing. The real SDK is sent exactly those two commands.
  `test_rule_25_*` (three tests) hold this. Nothing here deletes.
- **26 (each part has only the access its job needs):** the store reads only its map's IDs, by ID. Left, as the handoff
  says, for the piece that wires the instance's parts: giving each part only the names it needs (D-104 point 2).
- **28 (the record is only added to):** doesn't apply.
- **30 (everything from outside is checked):** each login reply and read reply is checked for shape, ID, organization,
  and value before use, and only Bitwarden's own 404 is not there. `test_rule_30_*` (23 cases) hold this.
- **33 (everything is pinned):** `bitwarden-sdk==2.1.0` exactly, and the lock pins it and `python-dateutil` by hash.
- **35 (the Warden's stop):** doesn't apply. The store doesn't act on a lane.
- **Build qualities:**
  - 1: the store's contract and `is_a_name` are reused, but the UUID shape repeats alert-hub's (see concerns).
  - 2: couldn't check is never not there or the value.
  - 3: four small files.
  - 4: the store meets `SecretStore`, checked through `read` in every test.
  - 5: 69 tests, and mutations show they bite.
  - 6: nothing dead.
  - 7: the outbound sentence and the Modules statement say what the code does.
  - 8: the new behavior is held by tests that `make check` runs.

## Standards followed

- **Code Brain 4 (never swallow an exception):** every `except` turns the SDK's error into couldn't check with a reason
  that names its type, or into not there for Bitwarden's own 404. `look_up` carries a comment that says so.
- **Code Brain 5 (never log secrets):** the store logs nothing, and `test_rule_23_the_store_logs_nothing` checks it.
- **Code Brain 3 (structured JSON logs):** no logging added. The SDK's forwarded Rust logs are under concerns.
- **Infra Brain 591, 592, 593 (no BWS token in a tracked file, in history, or inline):** test tokens are made at run time
  and aren't in the token's shape. The secrets check passed over files and history.
- **Infra Brain 595 (reference by stable ID):** the code's name maps to an ID, and Bitwarden is asked by ID only.
- **Infra Brain 3035 (a secret holds only its value):** only `value` is read from a reply. `key` and `note` are ignored.
- **Infra Brain 598 (least privilege):** only the IDs the map names are read, with the read call alone.
- **Infra Brain 596 and 597 (a manifest per repository):** don't apply (D-104).
- **Security standards (secrets never printed, logged, committed, or on a command line):** the token goes in-process to
  the SDK, and nothing prints it.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff and pyright pass with no suppression comment, and
  CI's `make check` passed.
