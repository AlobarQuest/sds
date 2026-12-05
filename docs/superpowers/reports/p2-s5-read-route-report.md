Outcome: done

# Report: the instance's route for reading the record (step 5, piece b2)

Worker W-445. Branch `hq/p2-s5-read-route`, from `origin/main` at `f388c2b`. PR: https://github.com/AlobarQuest/sds/pull/83 (not merged).

## What I built

- **`GET /record`** on the client paths' router (`src/sds/instance/web/client_paths.py`). It's
  behind the same `X-Change-Manager-Credential` check and the same `Authorization: Bearer` token as
  the write routes. "record" is the model's word, and the words check passes on it.
- **One home for the credential-and-token step.** `_opened(credential, request)` checks the
  credential (403 and a log line naming why, as before) and gives the bearer token or None. The
  write routes' `arrived` depends on it and then reads the body. The read route depends on it alone,
  so it never reads a body. Every existing test in `tests/instance/web/client_paths/` passes
  unchanged, including the `watched.reads == 0` tests.
- **The token first.** `_read` answers `LOGIN_REFUSED` for no token. Otherwise it checks the token
  with `sds.intake.keeping.who_asked`, and only then calls `members()` and
  `read_the_record(record, members)`. A refused token, or one that couldn't be checked, reads
  neither. The person `who_asked` names isn't compared with the portfolio (HQ choice 3).
  `record/read_the_record.py` is unchanged.
- **The wire form**, in a new module, `src/sds/instance/web/record_reply.py`. The reply is one
  JSON object, `{"works": [...], "unread": [...]}`:
  - Each work: `work`, `member` (`client`, `name`), `entries`, `place`, and `versions`.
  - Each entry is `sds.record.rows.row_of`'s row, with `at` as ISO 8601 with its offset.
  - `place` is `stage`, `round`, `finished`, `stopped`, and `cancelled`, or `null` when the work
    hasn't entered the flow.
  - Each version: `number`, `content`, `fingerprint` as `sha256:<hex>`, `may_answer`, and
    `refusal`, which is the `CantAnswer` member's name, `CouldntRead` for a `CouldntRead` (its
    class name only), or `null`.
  - Each unread work: `work` and `why` (the `Unreadable` member's name). Its `error` (a type
    name, or none) goes only in the log line `client path work unread`, with `why`.
- **Three answers.** The works are 200. A refused token is 400 with the `Refusal` member's name. The
  following are 503 couldn't check:
  - `Unread` (its reason goes in the log line only).
  - A checker that couldn't check.
  - Members that raise or can't be read.
  - Anything `read_the_record` raises.
  - Any failure while building or rendering the reply (`row_of`'s `CantBeKeptError`, a value JSON
    refuses); the log names the error's type only.

  A refused credential is still 403. The 200 reply carries `Cache-Control: no-store`.
- **`ReadsAndAdds(Record, WorkList, Protocol)`** in `client_paths.py`, the record type the factory
  takes, as HQ answered in `p2-s5-read-route-question-answered.md`.
- **Docstrings:** `client_paths.py`'s module docstring and the instance's area statement
  (`src/sds/instance/__init__.py`) describe the read route, its order of checks, its answers, and
  its reply (build quality 7). `record_reply.py`'s docstring states the wire form.

### Small choices the model leaves open

- The path is `/record`.
- Unread works go in their own list, `unread`, beside `works`. `read_the_record` already puts them
  after the readable ones, so the order is unchanged.
- An entry's `at` is the entry's own time in its own offset (`entry.at.isoformat()`), which is the
  same moment as the row's UTC `at`. The row's `zone` is beside it. A test pins that each wire entry,
  with `at` parsed back, equals `row_of`'s row.
- Where a work stands names the stage by its value (`"Decide"`), as the row's `stage` column does.
- The read doesn't use the clock, so there's no clock fault on this route.
- `_members` takes the path, so its log line names the route that called it.
- The read logs `client path read` with the counts of works and unread works, and nothing they hold.
- I took two findings from `/code-review`: a `read_the_record` that raises gives 503, not 500
  (choice 4's "anything else fails"), and the 200 reply says `Cache-Control: no-store`.

## Departures

**HQ, confirm option 1 in light of a correction.** My question said `PostgresRecord` has `works()`,
and that the production record already fits `ReadsAndAdds`. That was wrong. `works()` is on
`PostgresWorkList`, which only reads, and no class in `src/` meets `ReadsAndAdds`. Only the test
fixture `ReadsAndAddsOnPostgres` does: a `PostgresRecord` that lists works through a
`PostgresWorkList` on the same engine. I built to your answer as written. The wiring piece needs a
record in `src/` that both adds and lists works, and `record/` was outside this piece. If you'd
rather the factory take the work list as a separate input, that changes the factory's arity and
belongs to a later piece.

HQ allowed one change outside the handoff's file list, in its answer to my question:

- `src/sds/instance/web/application.py`, line 28: `from sds.instance.web.client_paths import
  client_paths` became `from sds.instance.web.client_paths import ReadsAndAdds, client_paths`.
- The same file, the former line 35, `from sds.orchestrator.record import Record`, is removed: it's
  the annotation's old import, and nothing else used it.
- The same file, line 52: `record: Record,` became `record: ReadsAndAdds,`.

No name, order, arity, or other line changed. The docstring already said "the record the paths read
and add to", so it didn't change.

## Tests and checks run

- New tests, written before the code they guard, under
  `tests/instance/web/client_paths/reading/`:
  - `test_the_read_route.py` (33): the order, member, entries, place, and versions; answerable,
    unanswerable (`NOT_ASKED`), and `CouldntRead` versions; a no-place work; an unread work by name, with its error in the log only;
    a foreign member's work, unread members, members that raise, a checker that can't check, a
    `row_of` failure, a non-JSON row, and a read that raises, each 503; a refused, missing, and
    non-bearer token reading neither members nor record; a missing, blank, padded, and wrong
    credential, each 403 before the token; no body read, on a record that lists works (200); the entry form equal to the row; the
    answer path taking the version as the read gives it; the log line; and `no-store`.
  - `test_another_audience_or_login.py` (5): D-128 on the read route, with the real login checker.
  - `test_rule_23.py` (9), `test_rule_28.py` (4), and `test_rule_30.py` (6).
  - I saw them fail first: the route answered 404.
- The read tests run on a PostgreSQL database of their own per test, through a fixture record,
  `ReadsAndAddsOnPostgres`, that really has `works()`.
- `make check` locally on `90ecafb`, with `SDS_TEST_DATABASE` naming my own `sds_test_hq_w_445`:
  `all checks: passed`, with `tests: passed (6838 tests collected, 6838 passed ...)` (6,781 at
  `f388c2b`, plus 57 new), `recorded failures: 0 failed`, `areas: passed (497 files of code)`, and
  `words: passed (505 files)`.
- CI on the PR, run 47533841510 on `90ecafb`: success. From its log: `tests: passed (6838 tests
  collected, 6838 passed`, `recorded failures: 0 failed`, `areas: passed (497 files of code)`,
  `words: passed (505 files)`, and `all checks: passed`. The one later commit fills in only these
  lines of this report.
- `/code-review` (high), on `2fa8537` plus its report: five findings, all nits. I fixed two in
  `cda282d`; the rest are under concerns.
- `code-standards risk`: `high-risk` (auth: `tests/instance/web/client_paths/reading/
  test_another_audience_or_login.py`).
- `vendor-review`, twice, each from a new `/tmp` directory:
  - `/tmp/w445-vendor-review-1`, on `cda282d`: approved. `Review complete: 2 of 2 seats succeeded;
    agy off by configuration`. Claude and Codex each approved with no findings; none dropped.
  - `/tmp/w445-vendor-review-2`, on `ddee513`, after the unread-work log line and the no-body test
    changed: approved, with the same result. Later commits change only this report.
  - agy: off by configuration.

## Files changed

- `src/sds/instance/web/client_paths.py`: the read route, `_opened`, `_read`, `_reply_with`,
  `ReadsAndAdds`, and the docstring.
- `src/sds/instance/web/record_reply.py` (new): the wire form.
- `src/sds/instance/__init__.py`: the area statement.
- `src/sds/instance/web/application.py`: the departure in the preceding section.
- `tests/instance/web/client_paths/conftest.py`, fixtures only: `ReadsAndAddsOnPostgres`,
  `CountsCalls`, `fresh`, `readable`, `make_flow`, `read`, and the docstring's paragraph about them.
  It imports `PORTFOLIO` and `AlsoOnPostgres` from `tests/record/reading/conftest.py`.
- Five new test files under `tests/instance/web/client_paths/reading/`.
- `docs/superpowers/reports/p2-s5-read-route-question-answered.md`: HQ's answer and my correction.
- This report.

## Self-review

- The read route takes `_opened` and nothing else from the request, so no path reads a body before
  the credential opens it, and the read never reads one.
- Every failure after the token check becomes couldn't check, and each log line names a type or
  `Unread`'s reason, never an error's text, an entry, or either header.
- The rule tests put both secrets where they can leak, and they search the response, its headers,
  stdout, stderr, the captured logs, and the alerts sent.

## Concerns

- **No class in `src/` meets `ReadsAndAdds` yet** (see the Departures section). Until the wiring
  piece builds one, a plain `PostgresRecord` passed through an untyped path would type-check and
  give 503 on every read.
- **Response caching isn't in the handoff's standards.** I added `Cache-Control: no-store` to the
  200 reply, because it holds the client's record. The refusal and couldn't-check replies hold no
  record data and don't carry it.
- **The read's reply has no cap and no paging,** and it loads every work's entries. The
  `api-conventions` road is unpaved; this is a follow-up for the backlog.
- `who_asked`'s person isn't compared with the portfolio, as HQ choice 3 says. If an instance ever
  holds more than one client, this has to change.
- The read tests' `test_rule_23.py` imports `RaisesWithTheSecrets` and `everything_written` from
  `../test_rule_23.py`, rather than copying them. Moving them to the conftest would change an
  existing test file.

## Rules followed

- **1** (no change without a decision): not built here. The read changes nothing.
- **2** (SDS acts alone only where something covers it): not built here. The read takes no act.
- **7** (only the client approves): not built here. The read approves nothing; the answer path,
  unchanged, takes approvals.
- **8** (house rules): not built here. The read applies no house rule.
- **9** (a breaking change never rolled out): not built here. Nothing is rolled out.
- **12** (an instance holds only its own client's secrets): not built here. The route adds no secret;
  it uses the credential check and login checker it's given.
- **14** (instances differ only in settings and secrets): not built here. The route has no
  client-specific code.
- **15** (one repeatable process creates an instance): not built here. Creating an instance is out
  of scope.
- **19** (a member's app can't reach its instance): not built here. Change Manager, not a member's
  app, calls the route; the app's reach is unchanged.
- **24** (an exposed secret is dealt with at once): not built here. The route exposes no secret.
- **31** (an approval is proven): not built here. The read records no approval.
- **33** (everything an instance runs is pinned): not built here. No dependency was added.
- **35** (the Warden's stop): not built here. The read takes no act a stop governs.
- **36** (a rolled-back change is held): not built here. Nothing is rolled back.
- **5** (the flow runs one way): the read adds no entry and moves no work.
- **6** (every stage is accounted for): unchanged; the read gives each stage's entries as recorded.
- **11** (the record names who acted): the read adds nothing, so it names no one. The token's
  person is checked but never recorded.
- **21** (work never waits silently): a read is a single synchronous call, safe to repeat; a
  couldn't check is an answer by name, never a silent wait.
- **23** (a secret never appears in a log or the record): neither header is logged or echoed; no
  `CantBeKeptError` text or `CouldntRead` reason reaches a reply, log, or alert. `test_rule_23.py`.
- **26** (only the access its job needs): the read needs no new access. It lists works with the
  running part's existing `SELECT` on `record.entries`, through the same engine.
- **28** (SDS only adds to the record): a read adds no row, whatever its answer. `test_rule_28.py`.
- **30** (everything from outside is checked before use): the credential, then the token, before
  the members or the record are read; a refused token reads neither. `test_rule_30.py`.

## Build qualities

1. One home: the credential-and-token step is `_opened`; an entry's fields are `row_of`'s row; the
   fingerprint's text is `Fingerprint.__str__`; the statuses are `STATUSES`.
2. Couldn't check is 503 and never shown as the list.
3. The wire form is its own module; the route's body is `_read` and `_reply_with`.
4. The factory's `record` contract is the `ReadsAndAdds` protocol, and pyright checks it.
5. Each behavior has a test on a real PostgreSQL record.
6. Nothing dead stays: `_opened`, `_read`, and `_reply_with` each have callers.
7. The module docstrings and the area statement say what the code does.
8. Not affected: no new standard.

## Standards followed

- **Code Brain 5 (BLOCK):** neither header is logged or echoed; no entry content goes in a log
  line. The rule 23 tests search every output.
- **Code Brain 4 (BLOCK):** each `except` answers by name and logs, with a "Not swallowed" comment.
- **Code Brain 3 (BLOCK):** the module's structlog logger, as before.
- **Code Brain 8 (WARN):** the caller gets `{"taken": "couldn't check"}`; the detail is in the log.
- **Code Brain 9 (WARN):** the app's correlation-id middleware binds the request id to each line.
- **Code Brain 7 (WARN):** each failure's log line names the path, the case, and the error's type,
  including each unread work's `why` and `error`.
- **Code Brain lesson 6:** both credentials ride in headers; the route takes no query parameter.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** ruff, pyright, and pytest pass in
  `make check`; the tests run on PostgreSQL.
- Not covered by the handoff's standards: response caching. See the Concerns section.
