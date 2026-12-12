Outcome: done

# Report: the landlord's launch asks, start and remove (D-163 A, D-164 D; piece L1)

Branch `hq/p2-s4-launch-start-remove`, from `f134f11`, with `origin/main` at `658f662` (sds #189)
merged in.

## What I built

- **The contract**, stated once in the new `src/sds/identity_and_secrets/landlord_launch.py`:
  - `START_PATH` (`/v1/launch/start`) and `REMOVE_PATH` (`/v1/launch/remove`), each ask's keys,
    statuses, and bounds (`MOST_CPU_MILLICORES` 64,000, `MOST_MEMORY_MIB` 65,536,
    `LONGEST_TIME_LIMIT_S` 86,400, and `EXPIRY_ALLOWANCE` 60 seconds).
  - `PINNED_IMAGE`: `<name>@sha256:<64 lowercase hex>`, where the name is an OCI-style reference
    with an optional host and port.
  - `StartAsk`: the nine values, checked when it's made. The work goes through `check_text(...,
    "a work's id")`. The round and number are whole numbers from 1, with `bool` refused. The image
    must be pinned and the commit must pass `is_a_commit`. Each limit runs from 1 to its ceiling.
    The repository's name isn't checked here, because a name of another shape is refused
    (`not_a_name`), not raised.
  - The answers: `Start` (`STARTED`, `ENDED`, `REFUSED`, `COULDNT_CHECK`) with `StartAnswer`, and
    `Remove` (`REMOVED`, `ALREADY_GONE`, `REFUSED`, `COULDNT_CHECK`) with `RemoveAnswer`. Each
    answer's `__bool__` raises. Started gives the launch's name and its zoned expiry. Removed and
    already gone give the launch's name.
  - `start_permit_for` and `remove_permit_for`: each allows only `POST` to its own path on its
    host.
  - The reply readers `start_answer_from` and `remove_answer_from`, plus `is_the_launch` (typed
    equality, so `true` or `2.0` isn't round 2) and `expiry_fault`. `expiry_fault` is the one home
    of the expiry bounds: after the time asked, and no later than the time limit plus the
    allowance.
  - The docstring states the landlord's side (D-163) and names the other three asks as later
    pieces.
- **The caller**: `LandlordCaller.start_launch(*, work, round, number, image, repository, commit,
  cpu_millicores, memory_mib, time_limit_s, now)` and `remove_launch(launch)`, built as
  `set_variable` is.
  - Both read the credential once at the ask and send through the one `_send` with the ask's own
    permit. `_send` now takes a `Mapping[str, object]` body, since a start sends whole numbers.
  - The reason is scrubbed of the credential.
  - A start whose work's id holds the credential gives couldn't check before sending, as the set's
    value does.
  - A started reply whose launch name holds the credential gives couldn't check. Tests found this:
    the test credential is a valid DNS label, so a landlord that echoed it as the launch's name
    passed the name check.
- **The module calls**, in the new `launch_call.py`: `start_ask`, `start_asked`, `start_reply`,
  `read_start_reply`, `remove_ask`, `remove_asked`, `remove_reply`, and `read_remove_reply`.
  - The reasons are fixed, in `REASONS`, with `COULDNT_START` and `COULDNT_REMOVE` for a reply
    that says couldn't check.
  - `read_start_reply(text, asked, now)` takes the time it reads at, and uses `expiry_fault`. A
    launch that has expired by then, or that outlives the time limit plus the allowance, gives
    couldn't check. This came from the Codex seat's review (below).
- **Shared**: `zoned_time` and `EXPIRES_AT` moved from `landlord.py` to `landlord_replies.py`, so
  the token ask and the start ask read an expiry the same way. `landlord.py` still exports
  `EXPIRES_AT`.
- **Docs**: one sentence in `identity_and_secrets/__init__.py`. The `landlord.py` and
  `landlord_replies.py` docstrings now name `landlord_launch` where they list each ask's file.

Nothing calls the new asks yet.

## Tests and checks

The tests came first: `tests/identity_and_secrets/landlord/launch/` failed at import before
`landlord_launch` existed. The new directory has 618 tests: `test_start.py`, `test_remove.py`,
`test_launch_call.py`, and `test_rule_21`, `_23`, `_25`, `_26`, `_30`, and `_33`. They cover every
case the handoff lists:

- started: one POST, the credential only in Authorization, and exactly the nine keys
- asking twice: the same launch, two POSTs
- ended (410)
- refused, both `not_on_the_list` and `not_a_name` with nothing sent
- each malformed value, with nothing read or sent
- couldn't check for each source of failure: no credential, no answer, the guard refusing, an
  unnamed status, a malformed body, extra or missing keys, another work, round, or number, a bad
  launch name, and an expiry with no zone, too early, or past the limit plus the allowance
- remove's four answers, including a reply about another launch

`pytest tests/identity_and_secrets`: 2,277 passed. Ruff check and format, and pyright on the area
and its tests, are clean.

`make check` (with `SDS_TEST_DATABASE` set to my own `sds_test_hq_w_552`):

- **First run**, on `79cc0c2` before the merge: lint, format, types, areas, words, secrets, secret
  files, pins, and exception text all passed, with `recorded failures: 0 failed`. Tests failed:
  13,868 collected, 12,742 passed. Every failure was the PostgreSQL connection
  (`fe_sendauth: no password supplied`) during the run. The same address connected afterwards,
  and the record tests pass when run alone. I couldn't tell why the connection failed then.
- **Final run**, on the committed tree with this report: the results are in the PR's
  description and in CI.

## Files changed

- New: `src/sds/identity_and_secrets/landlord_launch.py` and
  `src/sds/identity_and_secrets/launch_call.py`.
- Changed: `src/sds/identity_and_secrets/landlord.py`, `landlord_replies.py` (docstring, plus the
  moved `zoned_time` and `EXPIRES_AT`), and `__init__.py` (one sentence).
- New: `tests/identity_and_secrets/landlord/launch/`, with `conftest.py` and nine test files.
- Pre-authorized assertion changes, and only these:
  - `tests/identity_and_secrets/landlord/conftest.py`: the stand-in landlord gains `START_PATH`
    and `REMOVE_PATH`, answering from the imported contract. It gives the same launch for the
    same work, round, and number, ended after a remove, removed and then already gone, and
    refuses a launch it didn't start.
  - `tests/identity_and_secrets/landlord/test_rule_21.py`: `vars(caller)` gains `_start_permit`
    and `_remove_permit`.
  - `tests/identity_and_secrets/landlord/test_rule_26.py`: the public-name lists gain
    `remove_launch` and `start_launch`.
  - `test_rule_25.py` at the landlord level is unchanged. The new `launch/test_rule_25.py` shows
    that the token, deploy, and set permits refuse both new paths.
- `set_call.py` and `deploy_call.py` are unchanged, so no call text changed.

## Self-review and reviews

- `code-standards risk`: **high-risk** (the `secrets` rule matched every changed file), so I ran
  `/code-review` and `vendor-review`.
- **`vendor-review`**: two of two seats succeeded (Claude and Codex). agy is off by configuration.
  - Claude approved with no findings.
  - Codex returned needs-attention with one medium finding: `launch_call.read_start_reply`
    accepted an expired launch as started. It was **reproduced**:
    `PYTHONPATH=. uv run --frozen pytest -p no:cacheprovider <dir>/repro/test_repro_expired.py`
    failed on `79cc0c2` and passes on the fix (`0f775c7`).
  - No finding was dropped.
  - The review's verdict was needs-attention, and that finding is now fixed. I didn't rerun the
    review on the fixed diff.
  - The review directory couldn't go under the worktree: `review-prepare` refuses with `--out
    must be outside the repository`. It was a new directory under `/tmp`, which I deleted when I
    finished.
- **`/code-review`** (medium) returned three nits. I left all three as they are, for these
  reasons:
  1. An expiry at or before `now` is refused even if the landlord's clock runs behind. The
     handoff's contract says "after the time asked", so I kept the lower bound strict. If HQ wants
     the allowance on both sides, that's a one-line change in `expiry_fault`.
  2. `identity_and_secrets` now imports `sds.propose.what_it_may_touch.check_text`. The handoff
     asked for this ("as `revert_writer` does; don't restate it"). That module imports nothing from
     SDS, so there's no cycle, and the areas check passed.
  3. If the landlord's launch name holds the credential, the start gives couldn't check with no
     name to remove. That launch is then removed only by its time limit, which D-163 guarantees.
     It's the safer of the two failures.

## Concerns

- **Follow-up (build quality 1):** `launch_call._named` reads an answer by its value. `set_call` and
  `deploy_call` hold the same one-line pattern inline. Giving all three one helper would change
  `deploy_call.py`, which this piece may not touch, so I kept the copy. A later piece that may
  touch `deploy_call` can do it.
- **A choice beyond item 4's letter:** I moved `zoned_time` and `EXPIRES_AT` into
  `landlord_replies.py`. It's a shared helper for two asks' contracts, not a call helper.
  `landlord_launch` can't import them from `landlord.py`, which imports it, so the other choice was
  a second copy. Build quality 1 decided it.
- The `make check` database failure is described above.
- **Small choices the model left open:**
  - The image name grammar: lowercase OCI components and an optional `host[:port]/`. A name with
    both a tag and a digest is refused.
  - Round and number have no upper bound.
  - The answer names are `Start.ENDED` and `Remove.ALREADY_GONE`.
  - Removed and already gone give the launch's name. Ended gives nothing more, since the caller
    asked for it.
  - A remove's launch name of another shape is refused with `not_a_name`, as the other asks do
    with a name.

## Rules followed

- **5** (the flow runs one way): doesn't apply. No stage or flow is touched.
- **6** (every stage is accounted for): doesn't apply. No stage record is touched.
- **11** (the record names who acted): doesn't apply. Nothing is written to the record.
- **12** (an instance holds only its own client's secrets): waits for step 6, as the handoff says.
  No test was written.
- **18** (no instance holds the full hosting credential; the landlord's short list): waits for
  step 6, with no test. The code adds two of the short list's launch asks, made only by the
  landlord caller.
- **21** (a retry is always safe): `launch/test_rule_21.py`. Starting twice answers the same launch
  both times with two POSTs, and starting again after a remove is ended. Removing twice gives
  removed, then already gone. The credential is read once for each ask, a retry after no answer
  is sent again, and the caller holds no credential.
- **23** (a secret never appears in a log, an answer, or the record): `launch/test_rule_23.py`.
  - The credential goes only in Authorization, never the URL or the body.
  - No answer, reason, `repr`, or call reply's text shows it, including when the landlord echoes it
    in any key or the body, when the source's reason or error holds it, or when the sender's error
    holds it.
  - A work's id holding it is never sent, including after JSON escaping a quote or backslash.
  - A launch name that holds it is never given.
  - Test secrets are joined when the tests run.
- **25** (a module acts only on what its work names; a delete says what it deletes):
  `launch/test_rule_25.py`.
  - Each ask is one POST to its own path.
  - Each permit allows only its own path, and refuses methods, hosts, near paths, and every other
    ask's path.
  - The token, deploy, and set permits refuse both new paths.
  - A remove's body, and its call's ask, name the launch before it's sent.
- **26** (only the secret store module holds the landlord credential): `launch/test_rule_26.py`
  checks that neither answer offers a public attribute that gives the credential. The existing
  `test_rule_26.py` checks the caller's public names, now five.
- **27, 28** (the record only grows): doesn't apply. No record entry is touched.
- **30** (everything from outside is checked before use): `launch/test_rule_30.py` has one test per
  reply check in the caller:
  - a body that isn't a JSON object
  - an extra, missing, or repeated key
  - another work, round, or number, or one of another type
  - a launch name of another shape
  - an expiry with no zone, at or before the time asked, or past the limit plus the allowance
  - an ended reply that isn't exactly the launch asked
  - a 403 that isn't the one refusal
  - a remove reply that isn't exactly the launch asked

  The same file runs each malformed case through `launch_call.read_start_reply` and
  `read_remove_reply`.
- **32** (a setting narrows): doesn't apply yet. The ceilings are the contract's bounds, and no
  setting is added.
- **33** (a pinned image): `launch/test_rule_33.py`. A start whose image isn't pinned by its digest
  raises before the credential is read or anything is sent. That covers a tag alone, a tag with no
  digest, a digest that's uppercase, too short, or too long, `sha512`, a missing name, a space or
  newline, and two digests.
- **34, 37** (Make can't change Verify's checks; a model's budget): don't apply. No model is
  called.
- **35** (the Warden's stop): doesn't apply. No lane acts.
- **9, 10, 36**: don't apply. No stage, record, or candidate is touched.

## Build qualities

1. **Every fact has one home.** Each path, key, bound, and the expiry check lives once, in
   `landlord_launch` or `landlord_replies`. The stand-in landlord imports them. `zoned_time` was
   moved, not copied. One copy remains: the answer-by-value line, named above as a follow-up.
2. **Couldn't check is never reported as fine.** Every reply the contract doesn't name, and every
   failure before sending, gives couldn't check with a reason.
3. **One part does one job.** The contract, the caller, and the call are each in their own file,
   and each function stays within Ruff's complexity limit of 10.
4. **Parts talk through a stated contract, and something checks it.** The landlord contract is in
   `landlord_launch`'s docstring and constants, and the call contract is in `launch_call`'s. Both
   readers are strict and tested.
5. **Tests prove behavior, and they run.** 618 new tests run through the real outbound guard and a
   stand-in landlord.
6. **Nothing dead stays.** `landlord.py`'s `_zoned_time` was removed when it moved. Nothing new is
   unused, apart from the asks no caller uses yet, which this piece adds on purpose.
7. **A document says what the code does.** The docstrings, the area statement, and the lists of
   each ask's file are updated.
8. **A standard that matters is checked by a machine.** The rules above are held by tests that
   `make check` runs.

## Standards followed

- **Code Brain 5** (never log or echo secrets, auth headers, or full bodies): no reason, answer,
  reply, or `repr` repeats the credential or the landlord's text. Reasons are fixed or name a
  status number. The guard's and the source's reasons are scrubbed, and the rule 23 tests prove it.
  A `ValueError` from a malformed value never repeats the value.
- **Code Brain 4** (never swallow an exception): the new code catches no exception. `zoned_time`
  keeps its "Not swallowed" comment where it moved, and `_send`'s catches are unchanged.
- **Code Brain 3** (structured JSON logs): no log line was added.
- **Code Brain 8** (no internals in an answer): the source's errors are named by type only, through
  the existing `read_credential`.
- **Lesson 6** (the credential goes only in a header): the tests check the URL, the other headers,
  and the body for both asks.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`**: Ruff check and format and
  pyright are clean, and `make check` is the gate. Tests are behavioral and were written before the
  code, rule tests are named `test_rule_<n>_...`, and nothing is skipped or marked.
- **Matching on exception types only**: nothing branches on an exception's text.
