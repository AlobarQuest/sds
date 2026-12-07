Outcome: done

# Report: the Warden's retry of stuck work, the act and its route (p2-s4-retry-stuck-route)

Worker W-481, branch `hq/p2-s4-retry-stuck-route`, base `53af67a`. `origin/main` had no new commits
at the final push.

## What I built

- **Who may retry** (`src/sds/orchestrator/retrying.py`): `CantRetry` with `CLOSED`, `CANCELLED`,
  `STOPPED`, `FINISHED`, and `NOT_STUCK`, checked in that order, and `refusal_to_retry(place)`. It
  gives None only when `place.stuck` is set and none of the earlier cases holds, so closed or
  cancelled work is refused even with a `Stuck` standing.
  - **Text homes:** `CLOSED`, `CANCELLED`, and `FINISHED` say the same as `CantClose`'s members, so
    they share them: each value is `CantClose.<member>.value`. `STOPPED` and `NOT_STUCK` are the
    retry's own texts.
- **The retry act** (`src/sds/orchestrator/retry_the_work.py`): `RetryArrival(Arrival)`,
  `retry_the_work(record, checker, arrived) -> IntakeAnswer`, and its act, `_RETRY`, with
  `by=ActorKind.WARDEN`, `may` from `refusal_to_retry` giving
  `refused(Refusal.CANT_RETRY, why.value)`, and `cant=Refusal.CANT_RETRY`. The entry it adds is a
  `Retried` at the stage and round where the work stands, whose `call_name` is
  `place.stuck.call_name`, read from the record. It adds nothing else (rule 7).
- **`one_act` widened, cancel and close unchanged.** The shape I chose: three methods on `Act`,
  which hold today's cancel and close behavior, and a subclass for the retry that overrides them.
  - `made(place, who, at)` builds the entry from where the work stands.
  - `screened(work, who, at)` builds the entry that's screened against the key columns before the
    record is read. For a cancel and a close it's at `FIRST`, round 1, as before. For the retry
    it's at Release with the call name `SCREENED_CALL_NAME` (`"screened"`), which is never stored.
  - `unstored(place, entry)` is the stored test: None when the place read after the add reads the
    work as the entry leaves it, or else the couldn't-check reason. For cancel and close it's
    `getattr(place, ended_as) == entry`, with today's reason text. For the retry, it's None when
    the work isn't closed or cancelled and `place.stuck` is no longer the `Stuck` with the entry's
    call name.
  - `Act`'s seven fields and its `__post_init__` checks are unchanged, so `test_one_act.py`
    passes as it stands. `entry` is typed `type[Entry]`, and the retry's `ended_as` is `"stuck"`,
    the `Place` field it answers. `cancel_my_work.py` and `close_the_work.py` didn't need to
    change.
  - Why a subclass and not callable fields: `tests/orchestrator/test_one_act.py`, which this
    handoff doesn't let me change, builds `Act` with exactly its seven keywords. New callable
    fields would need defaults that depend on `entry`, which a dataclass default can't read.
- **`Refusal.CANT_RETRY`** ("the Warden can't retry the work") in `src/sds/intake/answers.py`, and
  one sentence in `Refusal`'s docstring naming `sds.orchestrator.retrying.CantRetry`.
- **`POST /retries`** in `src/sds/instance/web/wardens_paths.py`: `RETRIES`,
  `RETRY_FIELDS = frozenset({"work"})`, and the same `ready`, `only`, `given`, and `reply` steps.
  To keep one home for those steps, the close's and the retry's routes share one inner function,
  `one_work`. Each route is one line that names its path, fields, arrival, and act.
- **Docstrings:** `wardens_paths.py`'s module docstring gives the retry's route as a bullet beside
  the close's, and says a hold's lift still has no route; its paragraph on the token check and
  rules 7 and 11 now names the retry too. `one_act.py`'s first paragraph names the retry. Its third
  paragraph's last sentence also changed (see Concerns). `Retried`'s docstring stays true, so I
  didn't change it. `tests/release/retried/conftest.py`'s docstring no longer says the route isn't
  built.

## Tests and checks run

Each new test was written before the code and seen to fail on `53af67a`: the orchestrator and
release tests with `ModuleNotFoundError: sds.orchestrator.retry_the_work`, and the route tests with
10 failures (404s) while the close's route tests passed.

The collected count rises by 87 over the base's 9,122: 83 new tests in new files, and 4 cases that
existing Change Manager tests add on their own because they're parametrized over every `Refusal`
member (`test_replies.py`, `test_answer_route.py`, `acceptance/test_the_route.py`, and
`acceptance/test_the_caller.py`, one each). Change Manager gives `CANT_RETRY` its generic text,
"The instance refused this, so nothing was recorded.", with 409, as it does `CANT_CLOSE`; no file
outside this handoff's list changed. I found the split by comparing per-file counts with the base
run's.

The new tests:

- `tests/orchestrator/retry/test_retrying.py` (15): each `CantRetry` case by name, closed,
  cancelled, and stopped with a `Stuck` standing, the order between them, not stuck at every
  stage, and each text.
- `tests/orchestrator/retry/test_retry_the_work.py` (21): stored with one `Retried` by the
  checker's Warden at Release in the same round, naming the `Stuck`'s call name, and no longer
  stuck. Each refusal through the act: not stuck, closed with no `Stuck`, closed with a `Stuck`
  standing, cancelled,
  stopped, and finished. A repeat retry adds nothing. Retry, then a second `Stuck`, then a second
  retry adds two `Retried`, one for each call name. With two `Stuck` entries standing, the retry
  names the later one. A close that wins the race leaves the retry refused by name and kept with
  no effect. Another Warden's retry that wins the race answers stored (see Concerns). The token
  and fields are checked before the record is read; the record is read, added to, and read again;
  no such work; the record unreadable on read or on add gives couldn't check. Work that isn't
  stuck never gets an entry, even if `refusal_to_retry` let it through.
- `tests/orchestrator/retry/test_rule_7.py`, `test_rule_11.py`, `test_rule_21.py`,
  `test_rule_23.py`, `test_rule_28.py`, `test_rule_30.py`, and `test_rule_35.py` (36 in all). At the
  act, a login the checker names as the client gives couldn't check, as `who_asked` answers any
  path for a person it doesn't take (D-128); HQ's list says "refused". Through the route with the
  real checkers, the client's token is refused as `LOGIN_REFUSED` (`test_the_retry_logins.py`).
- `tests/release/retried/test_the_retry_act.py` (1): after a retry made through `retry_the_work`,
  Release's call is `"<PUT>, after the Warden's retry 1"`, in round 1.
- `tests/instance/web/wardens_paths/test_the_retry_route.py` (8): stored 200, a second retry and
  work at Decide refused with `CANT_RETRY`, a field other than `work` refused as `NOT_A_REQUEST`,
  couldn't check 503, a token the Warden's checker doesn't know refused, a wrong credential 403
  before the token, and no reply or log line repeating the work's name or the token.
- `tests/instance/web/wardens_paths/test_the_retry_logins.py` (2): with the real checkers, the
  Warden's own token retries and names the Warden, and the client's token is refused as
  `LOGIN_REFUSED`.

No existing test assertion changed.

### Mutations

Each was applied by hand, run, and reverted.

| Mutation | Caught by |
|---|---|
| (a) `refusal_to_retry` answers None for any stuck work before checking closed | `test_retrying.py::test_closed_work_with_a_stuck_entry_standing_is_refused_as_closed`, `test_retry_the_work.py::test_closed_stuck_work_is_refused_as_closed`, and 5 more |
| (b) the retry's call name is `"merge"`, not `place.stuck.call_name` | `test_rule_30.py::test_rule_30_the_retried_call_name_is_the_stuck_entrys_from_the_record`, `test_retry_the_work.py::test_stuck_work_is_retried_by_the_warden_at_release_in_its_round`, `tests/release/retried/test_the_retry_act.py`, and 3 more |
| (c) the route answers stored for a refused retry | `test_the_retry_route.py::test_a_second_retry_is_refused_as_cant_retry`, `test_work_that_isnt_stuck_is_refused_as_cant_retry`, `test_the_retry_logins.py::test_the_clients_token_is_refused_and_adds_nothing`, and 3 more |

A fourth, after the first push: `refusal_to_retry` refuses closed work only when it's also stuck.
`test_retry_the_work.py::test_closed_work_with_no_stuck_entry_is_refused_as_closed` catches it,
with one more.

### Final check

`SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_481 make check`, with this report
committed:

- `lint: passed (701 Python files)`, `format: passed`, `types: passed`
- `tests: passed (9209 tests collected, 9209 passed)`: the base's 9,122, 83 new tests, and 4 new cases of Change Manager tests parametrized over `Refusal`
- `recorded failures: 0 failed`, `areas: passed (702 files of code)`, `words: passed (710 files)`,
  `secrets: passed`, `secret files: passed`
- `all checks: passed`

No timing-only failure came up, so nothing was rerun. The only commit after this check fills in
these lines.

### CI

PR #119, run 47795189482 on `5defb53`: `make check` passed, `tests: passed (9209 tests collected,
9209 passed)`, `all checks: passed`. The only commit after `5defb53` adds this section.

### Reviews

- `/code-review` (medium): three nits. I fixed two: `one_work`'s local named `arrived` shadowed
  the imported `arrived`, so it's `sent`; and the retry's `made` built a deliberately blank call
  name for work that isn't stuck, so it raises `ValueError("only stuck work is retried")`, with a
  test. The third: `ended_as` means "the field that holds the entry" for cancel and close and "the
  field the entry answers" for the retry. I kept it, since `test_one_act.py` requires `ended_as`
  to be a `Place` field, and both docstrings say what it means for the retry.
- `code-standards risk`: `high-risk`, `auth: tests/instance/web/wardens_paths/test_the_retry_logins.py`.
- `vendor-review`: run with its review directory in `/tmp/w481-vendor.pQIvyt/review`.
  "Review complete: 2 of 2 seats succeeded; agy off by configuration." Claude approved with one
  low finding, Concerns 1; Codex approved with no findings; agy: off by configuration. The one
  finding is labeled `cited`: I didn't write a separate reproduction, but the behavior it states is
  pinned by `test_a_retry_that_loses_the_race_to_another_wardens_retry_answers_from_the_record`,
  which asserts the stored answer. No finding was dropped. The review approved the change.

## Files changed

- New: `src/sds/orchestrator/retrying.py`, `src/sds/orchestrator/retry_the_work.py`.
- Changed: `src/sds/orchestrator/one_act.py`, `src/sds/intake/answers.py`,
  `src/sds/instance/web/wardens_paths.py`.
- New tests: `tests/orchestrator/retry/` (`conftest.py` and 9 test files),
  `tests/instance/web/wardens_paths/test_the_retry_route.py`,
  `tests/instance/web/wardens_paths/test_the_retry_logins.py`,
  `tests/release/retried/test_the_retry_act.py`.
- Changed tests: `tests/instance/web/wardens_paths/conftest.py` (adds `RETRIES`, the `retry` and
  `stuck_work` fixtures, and re-exports `stuck`), and `tests/release/retried/conftest.py` (its
  docstring only).
- This report.

## Self-review

- The retry's call name is read only from `place.stuck`; the arrival has only `work`, and the
  screened call name is a constant that a test proves never reaches the record.
- Cancel and close run through the same `take` as before. Their `made`, `screened`, and
  `unstored` are the base methods, which hold today's code. Their tests all pass unchanged.
- The route adds no log line of its own; it uses `reply`, which logs the path, the answer, and the
  refusal only.
- `_Retry.made`'s `ValueError` sits outside `take`'s `try`. `take` asks `may` before `made`, and
  `may` refuses work that isn't stuck, so the error is reachable only if `refusal_to_retry` changes
  to let such work through. A test proves the error is raised and nothing is added in that case.

## Concerns

1. **A retry that conflicts with another Warden's retry answers stored.** Between the read and the
   add, another Warden can retry the same `Stuck`. The record refuses the second `Retried` as a
   conflict (another `by`), and the act reads the record again. Under the handoff's stored test,
   the work isn't closed or cancelled and the `Stuck` no longer stands, so the answer is stored,
   though the record holds only the other Warden's retry. A repeat close in the same race answers
   refused. A test pins this (`test_a_retry_that_loses_the_race_to_another_wardens_retry_answers_from_the_record`).
   If HQ wants it refused, `take` can pass whether the add conflicted, and answer from `may` then;
   cancel and close wouldn't change. Two retries by the same Warden are one repeat, since `at`
   isn't compared, so they add nothing and both answer stored. The same holds for a `Stopped` added
   between the read and the add: the retry's stored test asks only about a close and a cancel, so
   the retry answers stored, where a close in that race is refused as `STOPPED`. The conveyor holds
   stopped work either way. Adding `place.stopped` to the retry's test would refuse it, if HQ
   wants that.
2. **Text outside the first paragraph changed in `one_act.py`.** The handoff says to change only
   the first paragraph. The third paragraph's last sentence said "stored only when the record reads
   the work as ended by this entry", which isn't true of the retry, so it now says "as this entry
   leaves it (`Act.unstored`)". `Act`'s docstring gained a paragraph on the methods. Build quality
   7 is why; nothing else in the text changed.
3. **Rule 21's limit after a retry (#118 follow-up 2).** This piece doesn't make it worse in kind,
   but it makes it reachable from the route: a retry through `POST /retries` leaves `arrived_at`
   as it was, so retried work counts as past Release's limit at once.
4. **Closing retried work before a new `Stuck` (#118 follow-up 3).** After a retry, the work isn't
   stuck and didn't come to the Warden, so `refusal_to_close` refuses it as
   `DIDNT_COME_TO_THE_WARDEN`. This piece makes that state reachable from the route too.
5. **Change Manager's caller test lists `/closes` among paths the guard refuses**
   (`tests/change_manager/test_rule_25.py`). It doesn't list `/retries`. Change Manager's caller is
   out of scope, so I didn't add it.

## Rules followed

- **Rule 1 (no change without a decision):** doesn't apply. The retry asks Release again on work
  already approved; it makes no change of its own.
- **Rule 2 (SDS acts alone only where something covers it):** doesn't apply; the act is the
  Warden's, not SDS's.
- **Rule 5 (the flow runs one way):** the retry adds an entry at Release in the same round; the
  work doesn't move back. `test_the_retry_act.py` shows the next call is in round 1 at Release.
- **Rule 6 (every stage is accounted for):** the retry adds no line and skips nothing; Release
  writes its own line after its call.
- **Rule 7 (only the client approves):** the retry adds one `Retried` and nothing else
  (`test_rule_7.py`); a retry of work waiting at Decide is refused and adds nothing.
- **Rule 8 (house rules):** doesn't apply.
- **Rule 9 (a breaking change never rolled out):** doesn't apply; nothing here rolls out or back.
- **Rule 10 (two acceptances):** doesn't apply; the retry doesn't accept, and Release still needs
  its acceptance.
- **Rule 11 (the record names who acted):** the `Retried` names the Warden the token checker names;
  a refused token and the client's login add nothing (`test_rule_11.py`,
  `test_the_retry_logins.py`).
- **Rule 12 (an instance holds only its client's secrets):** doesn't apply; no secret is read or
  held.
- **Rule 14 (instances differ only in settings and secrets):** the route is in every instance's
  code, with no setting.
- **Rule 15 (one repeatable process makes an instance):** doesn't apply.
- **Rule 18 (no instance holds the full hosting credential):** doesn't apply.
- **Rule 19 (an app can't reach its instance):** doesn't apply.
- **Rule 21 (work never waits silently; a retry is safe):** a retry sent again adds nothing
  (`test_rule_21.py`). The time limit after a retry is HQ's follow-up (Concerns 3).
- **Rule 23 (a secret never appears in a log or the record):** no answer, reply, or log line
  repeats the token or the work's name (`test_rule_23.py`, `test_the_retry_route.py`).
- **Rule 24 (an exposed secret is dealt with at once):** doesn't apply.
- **Rule 26 (each part has only the access its job needs):** the act reads and adds to the record
  only; the route opens only with Change Manager's credential.
- **Rule 27 (Release puts live the candidate Verify checked):** unchanged; Release's code doesn't
  change.
- **Rule 28 (SDS only adds to the record):** the retry only adds, and a retry that loses to a close
  edits nothing (`test_rule_28.py`).
- **Rule 30 (what arrives is checked before use):** the token, then the name and time, then the key
  screen, all before the record is read; the call name comes from the record (`test_rule_30.py`).
- **Rule 31 (an approval is proven):** doesn't apply; no approval is added.
- **Rule 33 (everything is pinned):** no dependency or pin changed.
- **Rule 35 (the Warden's stop outranks everything):** with the stop set or unreadable, the
  conveyor holds retried work and runs nothing (`test_rule_35.py`).
- **Rule 36 (a rolled-back change is held):** doesn't apply.

## Build qualities

1. **One home for each fact:** the shared refusal texts are `CantClose`'s; the route's steps are in
   one function; the act's steps are `one_act`'s.
2. **Couldn't check isn't fine:** an unreadable record, a failed add, and a checker that can't
   check each answer couldn't check, and the route gives 503.
3. **One part, one job:** `retrying.py` says who may retry, `retry_the_work.py` makes the entry, and
   the route only reads the call.
4. **A stated contract, checked:** `Act`'s methods are its contract with each act, and the cancel's
   and close's tests run through the base methods unchanged.
5. **Tests prove behavior, and they run:** 83 new tests run in `make check`, on PostgreSQL for the
   route; three mutations were each caught.
6. **Nothing dead stays:** the route's duplicated steps became one function; no code is left over.
7. **A document says what the code does:** the module docstrings were updated where they became
   untrue (Concerns 2).
8. **A standard that matters is checked by a machine:** no new standard is added.

## Standards followed

- **Code Brain 4 (never swallow an exception):** the act's `except` clauses are `one_act`'s, each
  giving an answer by name. The retry adds no `except`.
- **Code Brain 5 (never log secrets, tokens, or bodies):** no reply or log line repeats the token,
  the work's name, or the body; `test_the_retry_route.py` checks the replies, stdout, stderr, and
  logs.
- **Code Brain 3 (structured JSON logs):** no log line added; the route uses `reply`'s.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and Pyright
  pass in `make check`; tests were written first; the PR's CI runs the same `make check`.
