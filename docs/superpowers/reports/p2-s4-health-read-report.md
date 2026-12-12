Outcome: done

# Report: the footprint's health address, and the health module's read (step 4; D-154, piece 1)

Worker W-525. Branch `hq/p2-s4-health-read`, from `origin/main` at `21acfd3`. `origin/main` hadn't moved when
I last fetched, so there was nothing to merge.

## What I built

1. **The footprint keeps a health address.** `Deploys` in `src/sds/members_and_directives/footprint.py` has
   two new required fields, `health_host` and `health_path`. They're checked against the outbound guard's `HOST`
   and `PATH` shapes, in the same way as the running-commit host and path. A refusal names the fact that's
   wrong and never repeats the value: "a footprint's health host isn't a host", or "... health path isn't a
   path". A `Deploys` can't be built without them. `DoesntDeploy` is unchanged. The module and class docstrings
   now describe the address.
2. **The health module**, in `src/sds/modules/health/`, is laid out as `running_commit` is:
   - `answers.py`: `HealthAnswer` holds a check's `Answer` (`sds.checks.result`: passed, failed, or couldn't
     check) and a reason. Passed has no reason; failed and couldn't check each need one. It can't be read as
     true or false.
   - `replies.py`: `answer_for(status)` gives passed for 200 (`HTTPStatus.OK`) and failed for any other status,
     with a reason that names the status. It never reads the body.
   - `reader.py`: `HealthReader` sends one GET through the guard, with no credential and with the GET permit
     for its host and path alone. It adds no tries of its own.
     - A reply gives `answer_for(reply.status)`. That covers a 503 the guard gives back after its tries.
     - `Redirected` is caught before `NoAnswer` and gives failed, naming the redirect's status.
     - `Refused` or `NoAnswer` gives couldn't check, with the guard's reason, which names only an error's type.
   - `call.py`: `MODULE = "health"`. The ask holds `host` and `path` only. The reply holds those two and the
     answer by its value, never a reason.
     - `read_reply` is strict and never raises on a reply. Any other shape, an unknown answer, other keys, or a
       host or path that wasn't asked gives couldn't check, in fixed words that never repeat the reply.
     - A couldn't check reply always gives `COULDNT_READ`, so a caller has one path for it. A failed reply
       gives `FAILED_READ`.
   - `__init__.py` says what the module takes in and gives out. It also says that Release (before the merge)
     and Watch and report (after the set time) call it in later pieces, and that the rollback, the hold, and
     the alert aren't built here. `reader.py`'s docstring says the same.
3. **Scope amendments from HQ (question 1).**
   - **(1b)** `src/sds/identity_and_secrets/outbound.py` adds `Redirected(NoAnswer)`, which holds the
     redirect's `status`. `_checked` raises it with the same reason text as before. Every existing `NoAnswer`
     catcher keeps today's behavior: `running_commit`'s reader still gives couldn't check for a redirect. The
     guard still never follows a redirect or tries it again.
   - **(2a)** `outbound.py` also gains `address(host, path)` and `get_permit_for(host, path)`, beside `HOST` and
     `PATH`. `address` raises the existing `ValueError` words and checks with `type(x) is str`.
     `get_permit_for` is the GET-only permit for one host and path. `running_commit/reader.py` and
     `running_commit/call.py` now import these, and their own copies are gone. The health module uses them too.
   - The files added to the allowed set: `src/sds/identity_and_secrets/outbound.py`,
     `tests/identity_and_secrets/test_outbound.py`, `src/sds/modules/running_commit/reader.py`,
     `src/sds/modules/running_commit/call.py`, and `tests/modules/running_commit/test_rule_26.py`, which changed
     only for the `permit_for` import moving to `get_permit_for`.
4. **HQ's answer to question 2 (a).** A reply whose body runs past the sender's `LARGEST_BODY` stays couldn't
   check. Nothing outside the allowed files changed for it (see Concerns).

## Tests and checks

- **New tests:** `tests/modules/health/` has 200 tests.
  - `test_answers.py`, `test_reads.py`, and `test_call.py` cover the answers, the reads, and the call.
  - `test_reads.py` covers:
    - 200 is passed, whatever the body: a body that fails any parse, an empty one, or one that says "down";
    - 500, 404, 201, 204, 401, and 418 are failed, with one try;
    - 301, 302, 307, and 308 are failed, naming the status and never followed;
    - 502, 503, and 504 are failed after the guard's 3 tries;
    - a refusal, no answer, and a status outside 100–599 are couldn't check.
  - The rule tests are `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`, `test_rule_26.py`, and
    `test_rule_30.py`.
  - `conftest.py` reuses `FakeApp` from `tests/modules/running_commit/conftest.py` rather than copying it.
- **`tests/identity_and_secrets/test_outbound.py`** has 23 new cases:
  - a redirect raises `Redirected`, which is still a `NoAnswer`, with its status and its old text;
  - a reply of the wrong shape is a plain `NoAnswer`;
  - `address` accepts a good address and refuses bad ones without repeating the value, including a `str`
    subclass;
  - `get_permit_for` allows a GET on its host and path and refuses everything else.
- **`tests/members_and_directives/test_footprint.py`** has 16 new cases:
  - a good health address is kept;
  - a `Deploys` missing either field can't be built;
  - a non-host or a non-path is refused, naming the fact and without repeating the value.
- **Existing tests changed only to pass the new `Deploys` fields:**
  - `tests/members_and_directives/test_footprint.py`, in its `deploys` helper;
  - `tests/members_and_directives/test_rule_30.py`, in its `deploys` helper;
  - `tests/release/after_the_merge/conftest.py`;
  - `tests/watch_and_report/conftest.py`.

  `tests/modules/running_commit/test_rule_26.py` changed only for the import. No test is skipped, and nothing
  went on `recorded_failures.toml`.
- **Collected count:** 11,545 at the base, 11,784 here. That's +239: 200 + 23 + 16.
- **`make check`**, with `SDS_TEST_DATABASE` set to my own database:
  - These pass: lint, format, areas, words, secrets, secret files, pins, exception text, and recorded failures.
  - The tests step fails on this host only. I ran the whole suite at the base (`21acfd3`, in a throwaway
    worktree under `/tmp`, since removed) and on this branch, and compared the failing sets. They are
    identical, 1,040 each: the PostgreSQL tests that log in as their own roles and fail with `fe_sendauth`
    (mostly `tests/record/**`, `tests/instance/web/**`, `tests/decide/*postgresql*`, and
    `tests/intake/test_something_happened.py`), plus `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`.
  - CI is the proof for those tests. None of my new or changed tests needs the database.
- **`code-standards risk`:** high-risk, because of the secrets paths `outbound.py` and its test.
- **`/code-review`** (medium) gave four nits.
  - Taken: each reader now builds its permit from its checked address (`get_permit_for(self._host,
    self._path)`), in both readers.
  - Not taken:
    - a redirect being failed is HQ's decision;
    - `Redirected` can't be copied or pickled, but nothing copies or pickles it;
    - no other `Deploys` builder exists in `src`.
- **`vendor-review`:** both seats that ran finished. That's Claude (approve) and Codex (needs-attention, one
  finding); agy is off by configuration. The finding was that a body over 16 MiB overrides the status. I
  **reproduced** it through the real `HttpsSender`: a 200 or a 500 with an oversized body gives couldn't check.
  I asked HQ (question 2), and HQ chose to keep that answer. So the review has one reproduced finding,
  accepted by HQ as a concern for a later piece. It isn't an unqualified approval.

## Files changed

- Source:
  - `src/sds/identity_and_secrets/outbound.py`
  - `src/sds/members_and_directives/footprint.py`
  - `src/sds/modules/running_commit/reader.py`
  - `src/sds/modules/running_commit/call.py`
  - `src/sds/modules/health/__init__.py`, `answers.py`, `replies.py`, `reader.py`, `call.py` (new)
- Tests:
  - `tests/identity_and_secrets/test_outbound.py`
  - `tests/members_and_directives/test_footprint.py`
  - `tests/members_and_directives/test_rule_30.py`
  - `tests/release/after_the_merge/conftest.py`
  - `tests/watch_and_report/conftest.py`
  - `tests/modules/running_commit/test_rule_26.py`
  - `tests/modules/health/conftest.py`, `test_answers.py`, `test_reads.py`, `test_call.py`, and
    `test_rule_21.py`, `_23`, `_25`, `_26`, `_30` (new)
- Docs:
  - this report;
  - `docs/superpowers/reports/p2-s4-health-read-question-answered.md`, HQ's answered question file, committed
    as earlier pieces did.

## Self-review

- **Couldn't check is never passed or failed.** Only an actual status reaches `answer_for`. Only `Redirected`
  is a status; every other `NoAnswer` is couldn't check.
- **Catch order matters.** `Redirected` is caught before `(Refused, NoAnswer)`, since it is a `NoAnswer`. A test
  holds this.
- **One home for each fact.** The GET permit and the address check live in the guard. The three answers are
  the checks' `Answer`, and the 200 is `HTTPStatus.OK`.
- **One smaller copy is left.** The call's key names (`"host"`, `"path"`, `"answer"`) are written again in
  `health/call.py`, as each module's call contract holds its own keys (see Concerns).
- **One behavior change in `running_commit`.** `running_commit` now refuses a `str` subclass as a host or path,
  because `address` checks with `type(x) is str`, as HQ said. Before, the reader's `isinstance` check let one
  through. The refusal words are the same.

## Concerns

- **An oversized health body is always couldn't check (HQ's answer to question 2, for a later piece).** The
  sender raises `BodyTooLarge` for a body over `LARGEST_BODY`, which is 16 MiB, before the guard can give back
  the status. So an app whose health reply is that large is always couldn't check, never passed or failed. It
  is asked again under rule 21's tries and then raised as an alert. To judge it by its status, the sender and
  the guard would need to give the status back.
- **`asked` and the call's key names in `health/call.py` repeat `running_commit/call.py`'s shape.** That's
  about 6 lines: a host-and-path ask read through `object_from` and `address`. I kept each module's call
  contract its own and didn't make one module import another's internals. A shared "address ask" helper
  would be a later, small move if HQ wants one.
- **Standards.** The Standards section covered the concerns this change touches. No uncovered concern.

## Rules followed

- **5 (the flow runs one way):** nothing here moves work between stages; the module is a read.
- **6 (every stage is accounted for):** no stage is changed or skipped. The joins to Release and to Watch and
  report come in later pieces.
- **21 (work never waits silently; a retry is safe):** the read is one GET and changes nothing. It adds no tries
  of its own and leaves asking again to its caller. `test_rule_21.py` shows that reading twice sends two GETs
  and gives the same answer for the same reply (passed, failed, or couldn't check).
- **25 (a module acts only on what its work names):** the reader sends one GET to the host and path it was made
  with, and the call's ask holds only those two. See `test_rule_25.py`.
- **30 (outside input is checked):**
  - The app's reply is judged by its status alone, and the body is never read: a body that fails any parse, or
    nests past reading, still gives passed on 200.
  - `read_reply` gives couldn't check in fixed words for every other shape. See `test_rule_30.py`.
  - The footprint's health address is checked when it's built (`test_footprint.py`).
- **9 (a break can be rolled back) and 36 (a rolled-back change is held):** not tested here; they wait on the
  rollback, as the handoff says. The docstrings say what a failed check will do in later pieces.
- **10 (two acceptances) and 27 (release the exact candidate):** don't apply. Nothing here accepts or releases.
- **11 (the record names who acted) and 28 (append-only record):** don't apply. Nothing here writes to the
  record.
- **18 (no instance holds the full hosting credential):** the read holds no credential and sends none.
- **23 (a secret goes from the store to its user):**
  - Every GET goes with no credential and no Authorization header.
  - No reason or `repr` holds the app's text, or the network's.
  - A call reply never holds the reader's reason.
  - See `test_rule_23.py`.
- **35 (the Warden's stop outranks everything):** doesn't apply. The module isn't joined to a lane yet.
- **The handoff names rule 26 (via the permit), and its tests cover it.** `test_rule_26.py` shows the reader's
  permit allows only a GET on its own host and path, and that the reader's send is asked about that permit
  alone.

## Build qualities

1. **One home:** the permit and the address check moved to the guard; `running_commit` keeps no copy. The
   answers reuse `sds.checks.result.Answer`, and the tests reuse `FakeApp`. The call keys are the exception
   (see Concerns).
2. **Three answers:** every check gives passed, failed, or couldn't check, and couldn't check is never read as
   either of the others. `HealthAnswer` can't be read as true or false.
3. **One job each:** the answer, the reply judgement, the reader, and the call each sit in their own file, each
   under about 100 lines.
4. **A stated contract, checked:** the call's ask and reply are a stated JSON contract. `read_reply` checks it
   strictly, and tests round-trip it.
5. **Tests prove behavior and run:** 239 new tests, none skipped.
6. **Nothing dead:** `running_commit`'s old permit and shape checks were removed.
7. **Docs say what the code does:** the footprint, guard, and module docstrings were updated.
8. **Machine-checked standards:** the repo's checks (areas, words, exception text, lint, and format) pass.

## Standards followed

- **Code Brain 5 (never log or echo secrets):** the read sends no credential, keeps no reply body, and a
  couldn't check reason names an error's type only. `test_rule_23.py` holds this.
- **Code Brain 4 (never silently swallow an exception):** the reader catches only `Redirected` (giving failed)
  and `Refused` or `NoAnswer` (giving couldn't check with a reason). Each `except` has a comment saying why.
  Nothing broader is caught.
- **Code Brain 3 (structured JSON logs):** no log line was added.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:**
  - Ruff lint and format are clean.
  - `make check` passes every check except the tests step, whose failures match the base's host-only set.
  - The tests exercise behavior through the real guard.
  - No suppression comment was added.
