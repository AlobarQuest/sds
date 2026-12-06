Outcome: done

# Report: the add-an-answer path takes the client's acceptance (step 5, piece f2; D-132)

Worker W-462. Branch `hq/p2-s5-acceptance-path`, from `origin/main` at `344f72d`. PR:
https://github.com/AlobarQuest/sds/pull/100 (open, not merged).

## What I built

- **The route.** `POST /answers` treats a body as an acceptance when its fields hold `round`. That
  body's fields go through `only(call.fields, ACCEPTANCE_FIELDS)` into an `AcceptanceArrival`, and
  then to `add_an_acceptance`. Every other body goes to `add_an_answer` exactly as before. A body
  that holds `round` and `number`, or any field the acceptance doesn't take, arrives with no fields.
  It's refused `NOT_AN_ANSWER` after the token's check. The route's one log line is
  `arriving.reply`'s, unchanged. `_answer` became `_from_values(kind, given)`, which serves both
  enums.
- **The wire.** `wire.py` gained `ROUND` (moved up from the read reply's block, value unchanged),
  `ACCEPTANCE_FIELDS = {WORK, ROUND, ANSWER, REASON}`, `ACCEPT = "accept"`, and
  `NOT_ACCEPT = "not_accept"`.
- **The module.** `src/sds/release/add_an_acceptance.py` holds `Acceptance` (values `wire.ACCEPT`
  and `wire.NOT_ACCEPT`), `AcceptanceArrival` (the token and the reason are `repr=False`), and
  `add_an_acceptance(record, checker, arrived) -> IntakeAnswer`. It runs in `add_an_answer`'s order:
  1. The arrival's type, then the token with `who_asked(..., expects=PERSON_AT_THE_CLIENT)`.
  2. The caps: the name at `KEY_TEXT_BYTES` and the reason at `REQUEST_TEXT_BYTES`.
  3. The whole fields. The round runs from 1 to `add_an_answer.LARGEST_NUMBER`, which is imported.
     A reason given with `ACCEPT` is refused `NOT_AN_ANSWER`.
  4. Characters the record can't keep, and the token held in a text.
  5. `refusal_of` on the entry itself, screened before the record is read. The entry's values all
     come from the arrival and the checker, so the path screens the entry it adds, not a stand-in.
     `KEY_COLUMNS` is imported from `add_an_answer`.
  6. The record read (`_read`, as `add_an_answer`'s).
  7. Whether the client may answer the round, then the add, then a second read.
- **The shared helper.** `src/sds/orchestrator/accepting.py` holds `CantAccept` and the judgment
  in the order choice 4 lists: `CouldntRead` for an unread door, `NOT_ASKED_FOR`, `STOPPED`,
  `CANCELLED`, `CLOSED`, `FINISHED`, `NOT_WAITING`, `NOT_THIS_ROUND`, and `ANSWERED`. It has two
  entry points:
  - `refusal_to_accept(place, round=None)` takes Verify's outcome from the place's line. The path
    calls it, and f3's read can too. Given no round, it judges the round the work stands in.
  - `refusal_once_verified(place, verified, round=None)` takes Verify's outcome as given.
    `next_move` has that outcome but is often given a place with no line; the existing tests build
    such places.
- **`next_move._forward`.** The order is kept: `_sds_check_accepts`, then `not_accepted` (the end),
  then `accepted` (the move to Release). Then it reads `refusal_once_verified(place, outcome)`:
  none gives the same `Wait("Release waits for the client's acceptance")`, and any other answer
  raises `UnstatedCaseError` naming it. Its docstring says so.
- **`place.py`.** `_clients_answer` is public as `clients_answer`, with its rule unchanged. The path
  reads the round's answer that stands through it, for the posted round.
- **`Refusal.CANT_ACCEPT`** = "the client can't accept or not accept the work". Its detail is the
  `CantAccept` member's value, and `Refusal`'s docstring has one line for it.
- **Docstrings:** `client_paths.py` (an approval or an acceptance, told apart by `round`),
  `wire.py`, `release/__init__.py` (one sentence), `next_move.py`, and `Refusal`.

### Repeats and races (choice 5)

`_answer_of(entries, entry)` is the one judging function, used before the add and after it.

1. It finds the answer that stands for the posted round with `clients_answer`.
2. When one stands, it judges choice 4 on the entries before it. It finds the position by identity,
   since entries that differ only in `at` are equal.
3. It answers `STORED` when the kind and the reason match, and `CANT_ACCEPT` with `ANSWERED`
   otherwise.
4. When no answer stands, it judges every entry, and none means the path may add.

After the add, or after a `ConflictError`, the path reads again and answers from the same function.
When nothing stands, or the record doesn't hold the entry's key, the answer is couldn't check.

As a result:

- The same accept sent after the conveyor moved the work to Release answers `STORED`.
- The same not-accept sent after the work ended answers `STORED`.
- An acceptance that loses a race to a stop is refused `STOPPED`, and the entry stays with no
  effect.

**How `add_an_answer`'s `standing == entry` treats a resend at a later time:** `Entry.at` is
`field(compare=False)`, so a resend at a later time is equal and answers `STORED`. I didn't change
that. `==` also compares `by`, so `add_an_answer` refuses the same approval from another login at
the client as `ANOTHER_ANSWER`. The acceptance path compares the kind and the reason only, as choice
5 says, so the same acceptance from another login at the client answers `STORED` and adds nothing
(`test_rule_21_the_same_acceptance_from_another_login_at_the_client_is_stored_once`).

## Tests and checks run

- **Collected:** 8,176 at `344f72d` before the change, 8,350 after (+174).
- **`make check`, locally on the final tree,** with `SDS_TEST_DATABASE` naming `sds_test_hq_w_462`:
  `lint`, `format`, and `types` passed (614 Python files). `tests` passed (8,350 collected, 8,350
  passed). `recorded failures` gave 0 failed. `areas`, `words`, `secrets`, and `secret files`
  passed. The run ended with `all checks: passed`.
- **CI, on `2d0770c`** (run 47642720145, the `make check` job, 6 min 42 s): success. `tests` passed
  with 8,350 collected and 8,350 passed. The tests check took about 5 min 56 s: its line came at
  11:20:54 UTC, and the preceding `types` line at 11:14:58. `recorded failures` gave 0 failed.
  `lint`, `types`, `areas`, `words`, `secrets`, and `secret files` passed, and the run ended with
  `all checks: passed`. The commit that adds this line changes only this report.
- **Mutations,** each applied alone to `add_an_acceptance.py`, run against the new tests, and
  reverted:
  1. The fields checked before the token: 3 tests fail
     (`test_rule_30_the_token_is_checked_before_anything_else_is_read[every field wrong]`,
     `test_rule_30_a_reason_over_its_cap_is_refused_even_with_accept`, and the route's
     `test_a_refused_token_is_refused_before_the_record_is_read[round and number]`).
  2. The reason-with-accept refusal dropped: 2 tests fail (`test_rule_30_a_field_that_isnt_whole_...`
     and the route's `test_an_acceptance_the_path_refuses_...`, each `[a reason with accept]`).
  3. `STORED` answered for the opposite answer: 10 tests fail (the `ANSWERED` case through the
     module and through the route, every `test_rule_28_another_answer_...` case, both race tests,
     and `test_rule_28_the_refusal_is_never_another_answer_s`).
- **`/code-review` (medium) on `main...HEAD`:** four findings. I changed nothing for them:
  1. `next_move` raises for ended work where it used to wait. Its only caller, the conveyor's
     `step`, returns stopped, cancelled, closed, and finished work before it calls `next_move`, and
     it turns `UnstatedCaseError` into a refused step, never a crash.
  2. `_after_adding`'s key check could override a refusal. It mirrors `add_an_answer`. A losing
     entry of the other kind is kept under its own key, and a `ConflictError` loser's key is held by
     the winner, so the check holds in both cases.
  3. `release` imports `wire`. Choice 3 says the `Acceptance` enum's values are `wire.ACCEPT` and
     `wire.NOT_ACCEPT`. `wire` imports only the standard library and Intake's answers, so there's no
     cycle.
  4. A stray `round` on an approval is treated as an acceptance. Choice 2 says exactly this.
- **`code-standards risk --repo .`:** `normal`, so `vendor-review` doesn't apply.
- **`origin/main`** hadn't moved from `344f72d` when I pushed, so the merge before the final push
  had nothing to bring in.

### The tests, by what the handoff asked

- **The token first:** a refused token with a body of neither shape, an acceptance body, and
  `round` plus `number` each give `LOGIN_REFUSED` (400). The record raises when it's read, which
  proves the path never reads it. In the module, every field can be wrong and the token still comes
  first.
- **Which path a body goes to:** `round` with `approve`, `number`, `fingerprint`, or an unknown
  field is refused `NOT_AN_ANSWER`. A body with no `round` goes to the approval path. An approval
  with its number is still stored, and the existing route tests pass unchanged.
- **Each field:** the round as a bool, as text, as 0, over `LARGEST_NUMBER`, and missing. The
  answer as `approve` and as text. A reason with accept; a blank, empty, or non-text reason. The
  name and the reason over their caps. A NUL and half a surrogate pair. The token in the name and
  in the reason. Each of `SECRET_SAMPLES` in the reason, refused by the screen, with a clean reason
  passing.
- **Each `CantAccept` case and `CouldntRead`:** through the module, and once each through the route
  (400 `CANT_ACCEPT`, or 503 with nothing more), adding nothing. The helper's own tests pin the
  order (finished or stopped work something happened to start is `NOT_ASKED_FOR`) and the call
  with no round, which never gives `NOT_THIS_ROUND`.
- **Through the real conveyor, on PostgreSQL:** an acceptance through the route, then a step, moves
  the work to Release with one `Accepted` and no `AcceptedByCheck`. A not-accept with f1's `REASON`
  ends the work with f1's `ENDED` lines, and only the `NotAccepted` entry, and no step, holds the
  reason. f1's helpers are imported from `tests/orchestrator/not_accepted/conftest.py`.
- **Repeats (rule 21) and races (rule 28):** both of those, plus the same answer added first,
  which is stored.
- **Rules 7, 11, 30, and 31** each have their own file in `tests/release/acceptance/`. Rule 7: a
  login that names any other kind of actor adds nothing. Rule 11: the entry names `WHO_ANSWERED`.
  Rule 30: the order of the checks and each field. Rule 31: the entry is a person's, never an
  `AcceptedByCheck`, and a token the checker doesn't prove adds nothing.
- **Rule 23:** for six sent cases and every refused case, nothing written holds the token, the
  reason, or the work's name. "Written" is the response, its headers, the alerts sent, stdout,
  stderr, and the log. The wrong-token case searches for the token sent as well as the good one.
  The positive control is that `client path answered` is in what was written.
- **The shared helper:** one parametrized test over nine places shows `next_move` waits exactly
  when `refusal_to_accept` gives none. `test_next_move_refuses_three_cases_the_helper_leaves_to_it`
  pins the three places where `next_move` raises and the helper gives none (see "Concerns").
- **Expected counts:** the parametrized tests over `Refusal` in `tests/change_manager/` gained one
  case each and pass on `page_text`'s fallback text, with no assertion changed.

## Files changed

- `src/sds/release/add_an_acceptance.py` (new)
- `src/sds/orchestrator/accepting.py` (new)
- `src/sds/release/__init__.py` (docstring)
- `src/sds/instance/web/client_paths.py`
- `src/sds/instance/web/wire.py`
- `src/sds/intake/answers.py` (one member and one docstring line)
- `src/sds/orchestrator/next_move.py` (the wait and its docstring)
- `src/sds/orchestrator/place.py` (`clients_answer` made public)
- `tests/orchestrator/accepting/test_accepting.py`
- `tests/release/acceptance/`: `conftest.py`, `test_add_an_acceptance.py`, `test_rule_7.py`,
  `test_rule_11.py`, `test_rule_21.py`, `test_rule_28.py`, `test_rule_30.py`, `test_rule_31.py`
- `tests/instance/web/client_paths/acceptance/`: `conftest.py`, `test_the_route.py`,
  `test_rule_10.py`, `test_rule_23.py`
- This report.

## Self-review

- The path adds only `Accepted` or `NotAccepted`, at Release, in the posted round, by the checker's
  person. It never adds after a refusal, and before the add it never reads anything the token
  hasn't opened.
- No existing assertion changed. Every test in `test_next_move.py`, the orchestrator's rule tests,
  f1's `not_accepted/` tests, and the conveyor tests passes as it was.
- The new tests sit in new subdirectories, each with its own `conftest.py`, so no existing conftest
  or rule test file changed.
- In the conveyor tests, nothing calls `run_to` past Verify or `run_accepted`. The only acceptance
  is the route's.

## Concerns

- **The helper reads a place, not the work's entries.** Choice 4 says it reads both.
  `next_move._forward` has only a place, so the helper is cut to a place. The entries are read by
  the path's `_answer_of`, which picks the entries before the answer that stands and builds the
  place from them. f3's read can call `refusal_to_accept(place)` as it is.
- **I read "Verify's line missing or not done or nothing needed" as "missing, or neither done nor
  nothing needed".** `_forward` waits after a "nothing was needed" line at Verify too (when Make
  made nothing), so `NOT_WAITING` for that line would leave work waiting that no one could answer.
- **Three cases `next_move` refuses aren't in choice 4's list, and the helper doesn't judge
  them:**
  - Decide's line isn't done.
  - Make made a candidate and Verify needed nothing.
  - Decide's approval can't be read.

  `next_move` still raises for each, before the helper is read. The path, though, takes an
  acceptance in those states. Each one is a record the conveyor already refuses by name, and an
  acceptance added there has no effect. Rule 10 says only the door decides who accepts. I didn't
  restate `next_move`'s conditions in the helper, which build quality 1 would weigh against.
  `test_next_move_refuses_three_cases_the_helper_leaves_to_it` pins this behavior. If HQ wants the
  path to refuse them, the move is to give these checks one home that both read.
- **`next_move` has a new `UnstatedCaseError`:** Verify is done for work someone asked for, with
  no answer, but the helper names a case (stopped, cancelled, closed, finished, or `NOT_WAITING`).
  The conveyor never reaches it, because `step` returns ended work first. It used to give `Wait`
  there.
- **Words:** "standing answer" is on the model's list of words not to use, so the code says "the
  answer that stands". No exception was added.
- **The test database:** I created the local database `sds_test_hq_w_462` for `make check` and left
  it in place, as earlier workers did with theirs.

## Rules followed

- **1** (no change without a decision): unchanged. The path takes acceptance at Release, after
  Decide's line.
- **2** (SDS acts alone only where something covers it): the path acts only on a person's proven
  answer. Work something happened to start is SDS's check's, refused `NOT_ASKED_FOR`.
- **5** (the flow runs one way): an acceptance moves the work to Release, and a not-accept ends it.
  Nothing goes back to Decide.
- **6** (every stage accounted for): the end after a not-accept writes f1's "nothing was needed"
  lines at Release and Watch and report, tested through the route.
- **7** (only the client approves the client's work): only a login the checker names as a person at
  the client adds an entry. Any other actor kind adds nothing (`test_rule_7.py`).
- **8** (house rules): not touched.
- **9** (a change that breaks the app never rolled out): not touched. The acceptance comes after
  Verify's check.
- **10** (two acceptances for work the client asked for): the path is the client's acceptance, and
  only for work someone asked for, once Verify has its line
  (`client_paths/acceptance/test_rule_10.py`). `next_move` waits exactly when the
  path may take it (one helper, tested over places), and the client's acceptance moves the work
  with no `AcceptedByCheck`.
- **11** (the record names who acted): the entry names the person the checker names
  (`test_rule_11.py`).
- **12** (an instance holds only its own client's secrets): not touched.
- **14** (instances differ only in settings and secrets): no client-specific code.
- **15** and **33** (one repeatable process; everything pinned): no dependency or process change.
- **16** (SDS checks a step done by hand): not touched.
- **18** (no instance holds the full hosting credential): not touched.
- **19** (a member's app can't reach its instance): not touched. The route is Change Manager's.
- **21** (work never waits silently; a retry is safe): a resent answer is stored and adds nothing,
  before and after the conveyor steps (`test_rule_21.py`). The wait keeps Verify's time limit.
- **23** (a secret never appears in a log or the record): the token is `repr=False`, refused when it
  sits in a text, and never logged. The reason and the work's name stay out of every answer and log
  line (`test_rule_23.py`).
- **24** (an exposed secret is dealt with at once): the path refuses a secret's shape in the reason
  with the record's own screen, so none reaches the record.
- **26** (each part has only the access its job needs): the route uses the record's add and read,
  and the login checker, and nothing more.
- **27** (Release puts live the exact candidate Verify checked): the acceptance names the round,
  and a round holds one candidate (choice 1).
- **28** (SDS only adds to the record): an answer that loses a race is kept with no effect and
  refused. Nothing is edited (`test_rule_28.py`).
- **30** (everything from outside is checked before it's used): the token, the caps, each field,
  the characters, the token in a text, and the secret screen are all checked before the record is
  read (`test_rule_30.py`).
- **31** (an approval is proven, and the record says what kind): the entry is tied to the proven
  login and recorded as a person at the client's (`test_rule_31.py`).
- **34** (Make can't change what Verify checks): not touched.
- **35** (the Warden's stop outranks everything): a stopped work is refused `STOPPED`, and an
  acceptance that lands after a stop has no effect.
- **36** (a rolled-back change is held): not touched.

## Build qualities

1. **One home:** the wait has one home (`accepting.py`), which `next_move` and the path both read.
   The round's answer that stands has one (`place.clients_answer`), and so do `LARGEST_NUMBER`,
   `KEY_COLUMNS`, and the wire's names.
2. **Couldn't check isn't fine:** an unread door, an unread record, and a record that doesn't hold
   the entry after the add are each couldn't check (503).
3. **One part, one job:** the route picks the path; the module checks and adds; the helper judges
   the round.
4. **A stated contract, checked:** the wire's names are shared by import, and the route tests check
   the statuses and the refusal names.
5. **Tests prove behavior:** shown by the three mutations.
6. **Nothing dead:** `_answer` was replaced by `_from_values`, which serves both enums.
7. **Docstrings say what the code does:** updated in every file that changed.
8. **Checked by a machine:** `make check` runs every test listed here.

## Standards followed

- **Code Brain 4 (never silently swallow):** each `except` in `add_an_acceptance.py` has a
  `# Not swallowed:` reason and gives an answer that names the error's type, as `add_an_answer`
  does.
- **Code Brain 5 (never log secrets or bodies):** the token, the reason, and the work's name stay
  out of every answer and log line, shown by `test_rule_23.py` with a positive control.
- **Code Brain 3 (structured JSON logs):** the route's one log line is `arriving.reply`'s structlog
  line, unchanged.
- **Roads `auth` and `error-logging`:** the login check is `who_asked`, reused. Errors are answered
  by type, never by text.
- **`linting-formatting`, `ci-gate`, and `testing-strategy` (`STANDARDS.md`):** Ruff lint and format
  and Pyright pass with no suppression comments, and every test runs in `make check`.
- **Concern not covered:** none.
