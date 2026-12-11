Outcome: done

# Report: a request body's JSON read moves onto the one home (p2-s4-json-home-arriving)

PR: AlobarQuest/sds#148 (open, not merged). Branch `hq/p2-s4-json-home-arriving`. Merged `origin/main` at
`6a26eeb` (sds #146) before the final push.

## What I built

- `src/sds/instance/web/arriving.py`: `_fields_of(body)` returns `object_from(body)` from `checks/json_object.py`
  when that isn't `None`, otherwise `NO_FIELDS` (choice 1). Its docstring says what it refuses: a body that isn't one
  JSON object, repeats a name at any depth, or holds a constant like `NaN`. `_RepeatedNameError`, `_once_each`, and
  `import json` are gone, because nothing else used them (choice 2). The module docstring's step 3 sentence now
  names the constant refusal and is rewrapped to 100 columns; nothing else in it changed (choice 4).
- **Named behavior change:** a body holding `NaN`, `Infinity`, or `-Infinity` at any depth now arrives with no
  fields, so every path refuses it after its token check (rule 30).
- `tests/checks/test_json_object_home.py`: `SITES` gains `instance/web/arriving.py` (choice 3).
- `tests/instance/web/wardens_paths/test_the_close_route.py`: `BODIES` gains `"a constant"` (`b'{"work": NaN}'`),
  which runs through both of the file's parametrized tests.
- `tests/instance/web/client_paths/test_the_body.py` (new):
  - Through 'add a request', bodies with `NaN`, with `Infinity` nested in an object, and with a repeated name nested
    in an object are each refused as `NOT_A_REQUEST` (400). The checker was asked for the token exactly once, and
    nothing is stored under the request's name.
  - Through `arrived` alone, on a minimal FastAPI app with the real credential check, the fields are `{}` for
    `NaN`, `-Infinity`, and a nested `Infinity`, and a plain object arrives whole. Over HTTP a client path refuses
    these bodies both before and after the change, because its fields are strings. So this test is the one that
    went red before the fix and green after it.

Choice 5's files (`change_manager/reading.py`, `checks/json_object.py`, `client_paths/`, and `wardens_paths/`
code) are unchanged.

## Tests and checks run

- **Red first:** with only the tests written, these 4 failed: `test_a_body_arrives_with_the_strict_reads_fields`
  for NaN, -Infinity, and nested Infinity, and `test_a_site_keeps_no_copy_of_the_guards[instance/web/arriving.py]`.
  After the fix they pass.
- Light-load test `tests/change_manager/test_light_settings_and_application.py`: passed locally.
- `uv run ruff check .`: all checks passed after one docstring line was rewrapped.
- Local `make check`: every check passed except tests. Recorded failures 0; words, exception text, areas,
  secrets, secret files, and pins all passed. Tests failed only because the PostgreSQL fixtures couldn't connect
  (see Concerns), so the database-backed tests were proven in CI.
- `/code-review` (medium, `origin/main...HEAD`): no findings.
- `code-standards risk --repo .`: `normal`, so `vendor-review` was not required and not run.

## Proof

- CI run **48680626913** (head `8efff8f`, before #146 was merged in): success.
  `tests: passed (10653 tests collected, 10653 passed: …)`, `recorded failures: 0 failed`, `words: passed (815
  files)`, `exception text: passed (806 files of Python)`, `all checks: passed`. That is 10,643 at `2d22764` + 10:
  - `test_the_body.py`: 7
  - the close route's "a constant": 2
  - `SITES`: 1
- sds #146 merged during this work. Its last CI count was 10,648 (run 48679402989). After merging `6a26eeb`,
  CI run **48682260442** (head `c21a04d`, which adds this report) passed.
  `tests: passed (10658 tests collected, 10658 passed`, `recorded failures: 0 failed`, `words: passed (815 files)`,
  `exception text: passed (806 files of Python)`, `all checks: passed`. 10,658 is #146's 10,648 + 10.

## Files changed

- `src/sds/instance/web/arriving.py`
- `tests/checks/test_json_object_home.py` (`SITES` only)
- `tests/instance/web/wardens_paths/test_the_close_route.py` (`BODIES` addition only)
- `tests/instance/web/client_paths/test_the_body.py` (new)
- `docs/superpowers/reports/p2-s4-json-home-arriving-report.md`

## Self-review

- The diff removes more than it adds. `_fields_of` is two lines and carries no guards of its own, which the
  `SITES` test now enforces.
- `object_from` returns `dict[str, object]`. It is returned as `Mapping[str, Any]`, as before. Paths keep reading
  `OpenedCall.fields` unchanged.
- No exception is caught in the new code. The home catches `ValueError` and `RecursionError` with its own
  not-swallowed comment. No exception text is read, and no body text reaches a log line or a reply.

**Small choices I made:**
- The new test file is in `tests/instance/web/client_paths/`, not directly in `tests/instance/web/`, so it can use
  that directory's existing fixtures (`post`, `checker`, `record`, `headers`). No fixture was added.
- The 'add a request' path was used.
- I added the `arrived`-level test, as explained above.

## Concerns

- **Local PostgreSQL:** the instructions' setup can't run the record's database tests on this host. `pg_hba`
  trusts only `devon` over TCP. The owner and running roles the fixtures create use `scram-sha-256` with no
  password, so connecting fails with `fe_sendauth: no password supplied`. I didn't change the host's configuration.
  CI ran those tests. I created `sds_test_hq_w_508` and dropped it at the end.

## Rules followed

- **30:** a client's or the Warden's body now goes through the full strict read before any field is used: names
  once at every depth, no non-JSON constants, and an object only. The token is still checked first; tests assert
  `checker.asked == [token]` and the close route's existing token-order tests.
- **23:** no body text, token, or credential reaches a reply or a log line. The reply names only the `Refusal`
  member.
- **28:** a refused body adds nothing. The tests assert that no entry is stored.
- **21:** the read is pure and idempotent, so a retried call gets the same answer.
- **1, 2, 7, 8, 31, 4, 5, 6, 9, 10, 27, 36, 11, 18, 19, 24, 26, 14, 15, 33, 35:** not touched. The change is
  limited to how a body's JSON is parsed before a path sees it. Who approves, the flow, stages, releases, the
  record's writers, credentials, hosting, and pinning are unchanged. Rule 33: no dependency was added, so pins
  passed.

## Build qualities

1. One home: the strict read now lives only in `checks/json_object.py`, and `arriving.py` keeps no copy. The
   `SITES` test enforces this.
2. A body that can't be read is a named refusal (400 `NOT_A_REQUEST` or `NOT_AN_ANSWER`), never "stored".
3. `_fields_of` does one job in two lines.
4. The contract with the paths (`OpenedCall.fields`, `NO_FIELDS`) is unchanged and covered by the existing path
   tests.
5. The new tests prove the behavior change and ran in CI.
6. The dead parser (`_RepeatedNameError`, `_once_each`, `import json`) was removed.
7. The module docstring and `_fields_of`'s docstring say what the code now refuses.
8. The `SITES` AST check is the machine check for quality 1 at this site.

## Standards followed

- **Code Brain 5 (BLOCK):** no body, token, or credential is logged or replied. No log line was added.
- **Code Brain 4 (BLOCK):** no new `except`. The home's catch already turns the error into a named answer and has a
  comment saying why it isn't swallowed.
- **Code Brain 3 (BLOCK):** no log line was added.
- **Code Brain 8 (WARN):** answers name a `Refusal` member only, never an error's text.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff is clean and `make check` passes in CI. Tests
  were written first and seen failing, and the behavior change has its own tests.
