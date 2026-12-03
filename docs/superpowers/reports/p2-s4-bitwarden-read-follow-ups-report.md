Outcome: done

# Build report: the Bitwarden adapter's read side, follow-ups 1, 2, 7, and 8

Handoff: `~/Projects/sds-hq/state/handoffs/p2-s4-bitwarden-read-follow-ups.md`. Branch:
`hq/p2-s4-bitwarden-read-follow-ups`, from `origin/main` at `8efae8a`. PR:
https://github.com/AlobarQuest/sds/pull/45 (open, not merged). Worker: W-403.

## What I built

- **The project check (follow-up 2; rules 12 and 30).** `BitwardenStore` takes `project_id` after
  `organization_id`. The store checks it as it checks the other IDs: a UUID in lowercase hex,
  refused as "the project's ID isn't a UUID in lowercase hex", which names the part, never its
  value. `value_in` (in `replies.py`) takes the project ID and refuses a reply in the following
  cases, each with its own reason:
  - another project: "Bitwarden's secret is in another project"
  - none: "Bitwarden's secret is in no project"
  - a project field that isn't one `UUID`, such as text or a list: "Bitwarden's reply's project
    wasn't one project's ID"

  The check sits in `_check_project`, a small helper, because adding it inline took `value_in`
  past Ruff's complexity limit (C901).
- **What a read reply holds for its project, at `bitwarden-sdk==2.1.0` (pin kept).**
  - `SecretResponse.project_id: Optional[UUID] = None` (`bitwarden_sdk/schemas.py` line 1085),
    parsed by `from_union([from_none, lambda x: UUID(x)], obj.get("projectId"))` (line 1097).
  - The SDK's core fills that field with the first of the server's projects for the secret:
    `response.projects.and_then(|p| p.into_iter().next()).and_then(|p| p.id)` (`bitwarden-sm`
    3.0.0, the version `python-v2.1.0`'s `Cargo.toml` pins, `src/secrets/secret_response.rs`
    lines 70-73).
  - Bitwarden's server refuses to put a secret in more than one project: "Only one project
    assignment is supported." (bitwarden/server at `72b095e`,
    `src/Api/SecretsManager/Models/Request/SecretCreateRequestModel.cs` line 46 and
    `SecretUpdateRequestModel.cs` line 56).
  - So a reply names one project or none. "More than one" can't arrive through the SDK. The
    wrong-shape case covers anything that isn't one `UUID`, a list included.
- **Clear only the session that failed (follow-up 1).** `_read` calls `_drop(session)` with the
  session that read. `_drop` takes the login lock and clears `_session` only if it `is` that
  session. A late failure from an older session leaves a newer one.
- **Drop the session only when it may be bad (follow-up 8): behavior unchanged, as the handoff
  allows.**
  - The Python SDK raises every failed command as a bare `Exception(response["errorMessage"])`
    (`bitwarden_sdk/bitwarden_client.py` lines 64-65).
  - The JSON layer only stringifies the core's error: `error_message: Some(err.to_string())`
    (`bitwarden-json/src/response.rs` lines 26-28 at tag `python-v2.1.0`).
  - The status is in the text alone: `Received error message from server: [{status}] {message}`
    (`bitwarden-core` 3.0.0, `src/error.rs` line 25). No type or attribute separates a 401 from
    a 429 or a 5xx.
  - So every failure other than Bitwarden's 404 still drops the session, and a comment at the
    drop says why. A parametrized test pins it for a plain failure, a 401, a 429, and a 503.
- **One home for a UUID's shape (follow-up 7; build quality 1).** `src/sds/modules/uuids.py`
  holds `UUID_HEX`, with its test `tests/modules/test_uuids.py`. The Bitwarden store imports it.
  Alert-hub's `ALERT_ID` is now `UUID_HEX`, and the unused `import re` there is gone. Line 79,
  which uses `ALERT_ID`, is untouched.
- **Documents (build quality 7).**
  - The Modules statement lists "the client's Bitwarden organization and project IDs" among the
    store's inputs.
  - `store.py`'s docstring says the store uses a reply only in the client's organization and
    project, and that a late failure from an older session leaves a newer one.
  - `replies.py`'s docstring cites the sources in the preceding list.
  - The package docstring (`bitwarden/__init__.py`) says a reply is used only for the secret asked
    for, in the client's organization and project. I read the handoff's "the adapter's module
    docstring" as this one, and updated `store.py`'s too.
  - `test_rule_12.py`'s and `test_rule_30.py`'s docstrings point at the project check's tests.

## Tests and checks run

- Baseline, before any edit, on `8efae8a`: `make check` gave `all checks: passed`, with **4072
  tests collected**, 4071 passed, and rule 2's listed recorded failure.
- After, on `7723232` (my change on `8efae8a`): `make check` exited 0 with
  `all checks: passed`, **4095 tests collected**, and 4094 passed. The checks lint, format,
  types, areas, words, secrets, and secret files all passed. The only recorded failure is rule
  2's listed one. The count grew by 23:
  - 11 in `tests/modules/test_uuids.py`
  - 12 in `tests/modules/bitwarden/test_store.py`: 3 project-ID part rows, 3 more session-drop
    cases, 1 late-failure test, 1 good-project test, and 4 bad-project cases
  - `test_rule_23.py` gained a row inside an existing loop, so its count is unchanged.
- The record tests need `SDS_TEST_DATABASE`. I created `sds_test_hq_w_403` on the local
  PostgreSQL server. Its name follows sds's `sds_test_` pattern and other sds workers'
  `sds_test_hq_w_<n>`, because the record's test-database guard refuses
  `orchestrator_test_hq_w_403`. I didn't drop it.
- CI on PR #45: run 47196232878 on `7723232` gave `success`: `all checks: passed`, 4095 tests
  collected, 4094 passed, and rule 2's recorded failure only.
- `main` then moved to `2117234`, so I merged it (`072fe62`, no conflicts, none of its files in
  `src/sds/modules/` or `tests/modules/`). `make check` on the merged tree exited 0 with `all
  checks: passed`: 4232 tests collected (main's merge brought its own new tests), 4231 passed, and rule 2's
  recorded failure only. CI run 47200193895 on `072fe62` gave `success` with the same numbers.

### Mutations

I ran each mutation against `tests/modules` and then restored the file.

| Item | Mutation | Result |
|---|---|---|
| 1 | The reply's project isn't checked (the `_check_project` call removed) | 4 failed: every bad-project case |
| 1 | Another project is let through (`if project != UUID(project_id)` made `if False`) | 1 failed: the another-project case |
| 1 | The project ID isn't checked when the store is built | 4 failed: 3 bad-part rows and rule 23's refused-part test |
| 2 | The session is cleared without comparing (`if self._session is session` made `if True`) | 1 failed: `test_a_late_failure_from_an_old_session_keeps_the_new_one` |
| 3 | A failed read keeps the session (the `_drop` call removed) | 5 failed: the 4 drop cases, including the 429 and the 503, and the late-failure test |
| 4 | The shared shape takes uppercase in every group | 3 failed: `test_uuids.py`'s uppercase case and two uppercase bad-part rows |

The handoff's own item 3 mutation ("a 429 drops the session") doesn't apply: a 429 already drops
the session and still does, as the preceding section explains.

## Files changed

- `src/sds/modules/uuids.py` (new): `UUID_HEX`.
- `src/sds/modules/bitwarden/store.py`: the `project_id` part, `_drop`, the shared `UUID_HEX`,
  and the docstring.
- `src/sds/modules/bitwarden/replies.py`: `value_in` takes the project ID, `_check_project`, and
  the docstring with sources.
- `src/sds/modules/alert_hub/replies.py`: `ALERT_ID = UUID_HEX`, its import, and `import re`
  removed.
- `src/sds/modules/__init__.py`: the store's inputs name the project ID.
- `tests/modules/test_uuids.py` (new).
- `tests/modules/bitwarden/conftest.py`: `secret` and `Made` carry a project.
- `tests/modules/bitwarden/test_store.py`: project-ID rows, the project-check tests, the
  parametrized session-drop test, and the late-failure test.
- `tests/modules/bitwarden/test_rule_23.py`: a project-ID row in the refused-part test.
- `tests/modules/bitwarden/test_rule_30.py`: the fixture calls pass the project, and the docstring.
- `tests/modules/bitwarden/test_rule_12.py`: the docstring.
- `src/sds/modules/bitwarden/__init__.py`: the package docstring.

`src/sds/modules/bitwarden/sdk.py` needed no change: the project is in the reply the SDK's
`get` already returns.

## Self-review

- I ran `/code-review` at medium on `origin/main...HEAD`. It found no blocking findings and
  three nits, each of which I handled on purpose:
  1. A 429 or 5xx drops the session. This is the handoff's fallback for item 3, kept and
     explained in the preceding sections.
  2. `ALERT_ID` is an alias of `UUID_HEX`. I kept the name because it says what alert-hub
     checks, and because the handoff scopes me to `ALERT_ID`'s line and its imports, so line 79
     stays as it was.
  3. A secret with no project is couldn't check. This is the model's rule: each client's
     secrets are in its one project. Every secret in a client's map has to be assigned to the
     client's project at Bitwarden. Concern 2 raises this for the secret inventory.
- `code-standards risk --repo .`: `normal`, so I didn't run `vendor-review`.
- The late-failure test needs no threads. The fake's `get` for the first session runs two reads
  through the store before it raises. This works because the store holds the login lock only
  around a login and a drop, never around a read.
- `_drop` waits for the login lock, so a failed read can wait behind a slow login before it
  answers. That's the cost of deciding under the lock, which the handoff asks for. Follow-up 4
  (a timeout) still covers a hung login.
- Pyright passes with no suppression comment.

## Small choices the model leaves open

- The project ID's argument position: right after `organization_id`.
- The module's name: `sds.modules.uuids`. Its test sits directly under `tests/modules/`.
- One reason, "wasn't one project's ID", covers both a wrong-shaped field and a list of
  projects, because the SDK can't carry more than one.
- `ALERT_ID` stays as a name bound to the shared pattern.
- The test database's name, `sds_test_hq_w_403` (see "Tests and checks run").

## Concerns

1. **The SDK keeps only the first project.** If Bitwarden's server ever allowed a secret in two
   projects, the SDK would report only the first, so the store couldn't see the second. The
   server refuses that today (see "What I built"). A pin bump rechecks
   `secret_response.rs` and the server's request models.
2. **Every mapped secret has to be in the client's project.** A secret that sits in the client's
   organization with no project assigned is now couldn't check. The secret inventory and setup
   process (ORC-021, D-113) have to assign each one.
3. **The test database's name.** The worker instructions name `orchestrator_test_hq_w_403`, but
   sds's record tests accept only a name that is `sds_test` or starts with `sds_test_`. I used
   `sds_test_hq_w_403`, as earlier sds workers did.
4. **I may have stopped another worker's check.** I started a stray `make check` by mistake
   (without the test database) and stopped it with `TaskStop`. I then ran
   `pkill -f "sds.checks.own_checks"`, which wasn't scoped to my worktree. Any other worker's
   `make check` running at that moment (2026-12-03, shortly before 21:05 UTC)
   would have stopped without an answer. A worker that saw "the runner stopped" then has this as
   the cause; rerunning its check is safe.
5. **Session drops on a 429 or 5xx (follow-up 8) remain** until the SDK reports a failure's
   status in a form other than its text.

## Rules followed

- **Rule 5 (the flow runs one way):** Doesn't apply. The store is a module, and nothing here
  moves work between stages.
- **Rule 6 (every stage is accounted for):** Doesn't apply. No stage's record is written here.
- **Rule 21 (work never waits silently):** Unchanged. Every read still makes one login or read
  attempt and answers. A retry is safe: a read changes nothing at Bitwarden. The time limit is
  follow-up 4, left out on purpose.
- **Rule 25 (a module acts only on what its piece of work names):** The store still asks only
  for the ID its map names. The project check only adds a refusal. Nothing deletes.
- **Rule 30 (everything from outside is checked before it's used):** The reply's project field
  is now checked by its type and against the client's project. Each failing case is couldn't
  check with its reason.
- **Rule 9 (a change that breaks the app never rolled out):** Doesn't apply. No rollout.
- **Rule 10 (two acceptances):** Doesn't apply. No acceptance is decided here.
- **Rule 16 (SDS checks a step done by hand):** Doesn't apply directly. Checking a reply's
  project also catches a secret placed by hand in the wrong project.
- **Rule 27 (Release puts live the exact candidate):** Doesn't apply.
- **Rule 34 (Make can't change what Verify checks):** Doesn't apply. No check in the checks
  area changed.
- **Rule 36 (a rolled-back change is held):** Doesn't apply.
- **Rule 11 (the record names who acted):** Doesn't apply. The store writes nothing to the
  record.
- **Rule 28 (SDS only adds to the record):** Doesn't apply. No record access.
- **Rule 37 (a model's work has a budget):** Doesn't apply.
- **Rule 12 (an instance holds only its own client's secrets):** The store now refuses a reply
  from any project but its client's. The organization, which every client shares, couldn't
  separate clients. Tested with ordinary tests, as the handoff says. Rule 12's own test (one
  client's secrets rotated alone) waits for step 6.
- **Rule 18 (no instance holds the full hosting credential):** Doesn't apply.
- **Rule 19 (a member's app can't reach its instance):** Doesn't apply.
- **Rule 23 (a secret goes from the store to the thing that uses it):** Each new reason is fixed
  text that names a case, never a field's value. A bad project ID is refused by naming the part:
  `test_rule_23_a_refused_part_is_named_and_its_value_never_repeated` has a project-ID row.
  Nothing logs.
- **Rule 26 (each part has only the access its job needs):** The project check needs only the
  read the store already makes. No new access.
- **Rule 14 (instances differ only in settings and secrets):** The project ID is a part the
  store is built with, so each instance can supply its own. Building it from settings waits for
  the secret inventory, as the handoff says.
- **Rule 15 (an instance is created by one repeatable process):** Doesn't apply.
- **Rule 33 (everything an instance runs is pinned):** `bitwarden-sdk==2.1.0` is kept. I added
  no dependency.
- **Rule 35 (the Warden's stop outranks everything):** Doesn't apply.
- **Build quality 1 (every fact has one home):** A UUID's shape lives in `sds.modules.uuids`
  alone.
- **Build quality 2 (couldn't check is never fine):** Every project case is couldn't check,
  never the value.
- **Build quality 7 (a document says what the code does):** The Modules statement and the
  adapter's docstrings are updated.

## Standards followed

- **Code Brain 4 (BLOCK), never silently swallow an exception:** An SDK error still becomes
  couldn't check with its reason. The existing comment at `look_up` says so, and the new comment
  at the drop says why the session goes. Nothing is swallowed.
- **Code Brain 5 (BLOCK), never log secrets:** Nothing logs. `test_rule_23_the_store_logs_nothing`
  still passes.
- **Code Brain 3 (BLOCK), structured JSON logs:** I added no logging.
- **Infra Brain 591, 592, and 593 (BLOCK), no Bitwarden access token in a tracked file:** Test
  tokens and IDs are built at run time. The `secrets` check passed over 327 files, 542 versions
  of files, and 44 commits.
- **Infra Brain 595 (WARN), reference secrets by stable ID:** The store still asks by ID only.
  The project is also checked by ID.
- **Infra Brain 598 (INFO), least privilege:** The store reads only its map's IDs, and now uses
  only those in its client's project.
- **Security standards (`build-agent-secrets.md`):** No secret printed, logged, committed, or
  put on a command line. I used no real credential, and no test reaches Bitwarden.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff (lint and format) and
  Pyright pass with no suppression comment. `make check` passes locally and in CI. The tests
  prove behavior, and each fix has a mutation that fails a test.
