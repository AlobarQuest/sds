Outcome: done

# Build report: the "add a request" path and Intake's "someone asked" door (D-105, D-106)

Worker W-386. Branch `hq/p2-s4-add-a-request`, from `origin/main` at `fe989e5`. PR: https://github.com/AlobarQuest/sds/pull/30.

## What was built

- **The path.** `sds.intake.add_a_request.add_a_request(record, checker, arrived)` is an in-process
  callable that meets the `AddARequest` protocol.
  - What arrives is a `Request`: the request's own name, the typed text, the client's login token
    as a `SecretValue`, and when it arrived. `text` and `token` are `repr=False`.
  - The checker is anything meeting `ChecksALogin`, the one method `check(token) -> TokenAnswer`
    that `LoginTokenChecker` has.
  - The record is a `sds.orchestrator.record.Record`.
- **The order of checks.**
  1. Something that isn't a `Request`, or whose token isn't a `SecretValue`, is refused before the
     checker is asked.
  2. The token is checked.
  3. The request is checked.
  4. One entry is added.
- **Who asked.** The entry's actor is the `Actor` in the checker's "who it is" answer, and nothing
  else.
  - A refused token gives refused, `Refusal.LOGIN_REFUSED`. Its reason is "its login was refused:"
    followed by the checker's refusal text.
  - A token that couldn't be checked gives couldn't check. So does a checker that raises, or one
    that gives something other than a `TokenAnswer`. The reason is scrubbed against the token, and
    a raised error is named by its type only.
  - Neither of those adds an entry.
- **The new entry kind.** `Requested(Entry)` is in `src/sds/orchestrator/entries.py`, a direct
  subclass of `Entry`.
  - It's by a person at the client only, at Intake, round 1, which `__post_init__` enforces, with
    `text` in the body.
  - Its `name` is its `work`, which is the request's own name, so the name has one home.
  - It's listed in `KINDS` (`bodies.py`) with its body and reader.
  - Its sample is in `every_kind` (`samples.py`), after `Moved`, so the record's conformance check
    and the round trip, migration, and rule 29 tests cover it.
  - No migration was needed: `entries.kind` has no check, and the body is JSON.
- **The work's identity.** The work is named from the request's own name, which the caller gives.
  Nothing mints a work id.
  - The same request sent twice is stored both times and gives one entry, even after its work has
    moved.
  - A different text or a different person under a stored name is refused as
    `Refusal.ANOTHER_REQUEST`.
  - **Beyond the handoff, from review:** a request whose name is already a work that no request
    started is refused as `Refusal.ANOTHER_WORK`. Without that check, a person's text would land in
    a running work's record. To decide this, the path reads `record.entries` once before it adds.
- **Rule 30 checks.** These run before the record sees the request.
  - The name and the text are each a `str` and not blank. The time is a `datetime` with a zone.
  - The name is held to the key's 512 bytes and the text to `REQUEST_TEXT_BYTES`. Both caps are
    checked right after the token, before anything else reads either whole.
  - The record's secret screen refuses a secret's shape by name (`A_SECRET`), without repeating it.
  - The request's own login token, typed into its text or its name, is refused as `A_SECRET`.
  - A NUL or half a surrogate pair in the name or the text, a name over the key's 512 bytes, and a
    text over the cap are refused as `Refusal.CANT_BE_KEPT`, "the record can't keep what it holds".
    None of these is refused as too big.
  - The text is stored as typed, with no trimming or normalizing. A test round-trips leading
    spaces, tabs, quotes, an emoji, a backslash, and trailing blank lines through PostgreSQL.
- **Shared checks.** The checks both doors run are in one module, `sds.intake.keeping` (build
  quality 1).
  - It holds `KEY_TEXT_BYTES`, `key_columns`, `is_text`, `has_a_zone`, `fits_a_text_column`,
    `refusal_of` (the screen, then the text columns and key lengths), and `refusal_of_adding` (how
    a record's error reads as an answer).
  - The "something happened" door uses it in place of its own copies. Its behavior is unchanged,
    and all its tests pass unedited.
- **The contract check.** `sds.intake.request_conformance.check_add_a_request(path, record, work)`
  gives a `Result` from 11 points (build quality 4). Its checkers are stand-ins that each give one
  `TokenAnswer`, and its tokens are made at run time. The points are:
  - A request is stored as the checker names, and the token isn't kept.
  - A repeat is stored once.
  - A conflict is refused.
  - Another work's name is refused.
  - A repeat after the move is stored once.
  - A refused login adds nothing.
  - An unchecked login adds nothing and isn't repeated.
  - An unreached record gives couldn't check.
  - A wrong field is refused.
  - What can't be kept is refused.
  - A secret, including the token itself, is refused and not repeated.
- **Answers.** `sds.intake.answers` gains `NOT_A_REQUEST`, `LOGIN_REFUSED`, `ANOTHER_REQUEST`, and
  `ANOTHER_WORK`. Its docstring covers both doors. The existing refusals' texts are unchanged.
- **The area's statement.** `src/sds/intake/__init__.py` adds only the path and its contract check
  to "Gives out".

### Choices made (the model leaves these open)

- **`REQUEST_TEXT_BYTES = 65_536`.** That's 64 KiB of UTF-8, about ten thousand words, more than a
  person types into a form. It sets the size of what one request adds to the record, what the
  secret screen reads, and what a model reads at Propose. The text is kept in the JSON body, so
  PostgreSQL could hold more. The cap is SDS's own choice, and its refusal says the record can't
  keep the text, as the handoff asks. It isn't D-101's "too big". Half a surrogate pair counts as
  its own bytes (`surrogatepass`), so the cap is checked before the text is read whole.
- **`Requested`.** I chose the name because `Asked` is already taken in `sds.orchestrator.calls`.
  HQ confirmed it.
- **The sample's position.** `Requested` comes after `Moved` in `every_kind`, because the record's
  tests read index 0 as `Moved`. The docstring says so. HQ confirmed it.
- **The caps come before the secret checks.** An oversize text or name that also holds a secret's
  shape is refused as `CANT_BE_KEPT`, not as `A_SECRET`. Either way it's refused, never stored, and
  never repeated. A name that holds the whole login token is always over 512 bytes, so it's refused
  as `CANT_BE_KEPT`. The test says so. The rule 24 piece may want to know this if it keys on
  `A_SECRET`.
- **The cap and the stored body.** The cap counts the text's UTF-8 bytes. The body is JSON, which
  writes a control character in six bytes, so a stored body can be up to six times the cap.
- **The rule tests' files.** The path's rule tests are in the existing `tests/intake/test_rule_<n>.py`
  files, because `sds.checks.recorded_failures` matches only that name. I first had them in
  `test_rule_<n>_add_a_request.py` files; review caught that, and I moved them.
- **A record that can't be read.** It gives couldn't check, "the record couldn't be read", in its
  own try, apart from the add.

## Scope

- **One change outside the handoff's files, approved by HQ:** in
  `tests/orchestrator/test_rule_11.py`, `test_rule_11_every_kind_of_entry_says_which_actors_it_accepts`
  counts 8 kinds of entry, up from 7. Nothing else in `tests/orchestrator/` changed. Its second
  assertion still checks `Requested.by_whom`.
- The flow test reuses `tests.orchestrator.conftest.Flow` and `InMemoryRecord` without editing them.
- The login service tests use `tests.identity_and_secrets.conftest`'s `login_service`,
  `keys_sender`, `outbound`, and `checker` without editing them. That's the merged
  `LoginTokenChecker`, with keys made at run time.

## Tests and checks

- **Collected tests:** 3,419 before (on `fe989e5`), 3,487 after (on `2a5e441`), which is 68 more.
- **Local `make check`,** on `191d753`, in a fresh clone of the branch after merging `origin/main`
  (which had no new commits since): `all checks: passed`. Every check passed, including `words` and `secrets`. `make check` took 6 minutes 48 seconds locally. The last code
  commit, `2a5e441`, added one test and the review fixes; CI ran the full check on it.
- **CI on the last code commit, `2a5e441`:** run 46754231534 passed. Its log ends with `all
  checks: passed`, with 3,487 tests collected and 3,486 passed; the one more is the recorded rule 2
  test. The tests check took about 8 minutes 26 seconds, from the `types:` line to the `tests:`
  line, under the 15-minute revisit line. Later commits change only this report.
- **Recorded failures:** unchanged. Only rule 2's listed test is on the list.
- **Why the clean clone:** I ran `make check` in a fresh clone under `/tmp/w386` because the
  worktree holds HQ's untracked `p2-s4-add-a-request-question-answered.md`. In the worktree,
  `tests/checks/test_make_check.py::test_a_copy_leaves_out_only_the_proofs` counts that file. The
  baseline run showed the same effect from my own question file.
- **Test database:** a throwaway PostgreSQL 16 I started under `/tmp/w386`, on port 55386, with
  database `sds_test_w_386`.

### Four mutations, each making tests fail

Each was applied to `src/sds/intake/add_a_request.py`, run against `tests/intake`, then reverted.

| Mutation | Result |
|---|---|
| The actor taken from what arrives (`by=Actor(person, arrived.name)`) | 5 failed |
| A couldn't-check token answered as who it is, so stored | 5 failed |
| The token kept in the entry's body (`text=arrived.text + token.reveal()`) | 7 failed |
| A repeat answered as a conflict | 4 failed |

`tests/intake/test_request_conformance.py` also holds 12 broken paths, each of which the contract
check fails, or answers couldn't check for the one that raises.

## Files changed

- `src/sds/intake/add_a_request.py` (new): the path, `Request`, `ChecksALogin`, and `AddARequest`.
- `src/sds/intake/request_conformance.py` (new): the path's contract check.
- `src/sds/intake/keeping.py` (new): the checks both doors share.
- `src/sds/intake/something_happened.py`: uses `keeping`, with no change in behavior.
- `src/sds/intake/answers.py`: four refusals, and the docstring.
- `src/sds/intake/__init__.py`: the area's statement.
- `src/sds/orchestrator/entries.py`: `Requested`, added only.
- `src/sds/record/bodies.py`, `src/sds/record/samples.py`: the kind and its sample, added only.
- `tests/intake/conftest.py`: request, checker, work record, and spy fixtures.
- `tests/intake/test_add_a_request.py`, `tests/intake/test_request_conformance.py` (new).
- `tests/intake/test_rule_11.py`, `test_rule_23.py`, `test_rule_28.py`, `test_rule_30.py`: the path's
  rule tests, added, with each file's docstring covering both doors.
- `tests/orchestrator/test_rule_11.py`: 7 to 8, as HQ approved.

## Self-review

- The first `/code-review` (high), on the first commit `7cd18f4`, gave five findings. I fixed all
  of them:
  - Lint and format: fixed.
  - A request under the name of a running work: now refused as `ANOTHER_WORK`.
  - The cap checked after the screen read the whole text: the cap is now checked first.
  - The `every_kind` docstring contradicted itself: reworded.
  - The rule tests' file names didn't match `recorded_failures`: moved into `test_rule_<n>.py`.
- The second `/code-review` (high), on `7cd18f4..HEAD`, reviewed the fixes and gave six findings:
  - **Important: another work's name is checked with a read, then an add.** Not fixed. Making it
    one act needs a change to the record's contract, which is outside this piece's files. It's
    stated in `_store`'s docstring and under concerns.
  - The cap wasn't checked first, and the name had none: fixed. Both caps run before anything else
    reads the name or the text.
  - The comment overstated what the cap bounds, given JSON escaping: reworded.
  - A failed read was reported as "the record didn't take it": fixed, with its own try and reason,
    and a test.
  - A different request on a work that has moved: no change. The record's own conflict check
    raises for it, as `is_repeat` does for any key with a different entry.
  - The `every_kind` docstring was still unclear: reworded.
- `code-standards risk`: `normal`, run again on the head, so `vendor-review` wasn't run.
- The rule tests were written before the code, and failed first on the missing module.

## Concerns

- **Not built, on purpose:** the HTTP route, Change Manager's credential, and rate limiting. Each
  token drives one keys fetch, with no cache (#29's follow-up 2). These come with the route piece.
  `MACHINE_CALLERS` holds only an instance and a module.
- **Which member a request is about:** the path takes no member field, as the model's bullet gives
  none. Propose needs to know which member.
- **No time limit before the first step (rule 21):** nothing finds stored requests to step them.
  A stored request has no time limit until the conveyor's first step moves it to Intake, because
  the limits count from a `Moved`. Whatever runs the conveyor needs to list works that have a
  `Requested` and no `Moved`.
- **Another work's name is checked with a read, then an add, not as one act.** A first step on the
  same name between the two could slip through, and then the request would follow the `Moved`. The
  conveyor only steps work it's given, so for now that needs a caller to step a name no request
  started.
- **Same-name check:** a name that equals an existing work's id was a gap the handoff didn't name.
  I closed it with `ANOTHER_WORK`. If HQ wants a different answer, the change is in one place,
  `_store`.
- **Rule tests named outside the pattern, in another area:** in
  `tests/identity_and_secrets/`, the `test_rule_<n>_login_token.py` files (from #29) don't match the
  name `sds.checks.recorded_failures` takes, `tests/<area>/test_rule_<n>.py::test_rule_<n>_...`. I
  checked the pattern against one of them, and it doesn't match. Those tests couldn't be listed on
  the recorded-failures list if one ever needed to be. They aren't this piece's to change.
- **Code standards not covered by the handoff's section:** none found.

## Rules followed

- **4 (One front door).** A request enters only as a `Requested` at Intake, round 1, which the
  entry enforces. A test shows the conveyor's first step moves the stored request's work to Intake.
  Rule 4's own test, `tests/orchestrator/test_rule_4.py`, is untouched.
- **5 (The flow runs one way).** The path adds one entry at Intake and moves nothing. A `Requested`
  at any other stage or round is refused when built.
- **6 (Every stage is accounted for).** The stored request adds no stage line, no Decide line, and
  no `approved by` fact, as a test shows. Intake's line is still the Intake stage's to give.
- **11 (The record names who acted).** The actor comes only from the checker's "who it is" answer,
  and a refused or unchecked login names no one. A different person under a stored name is a
  conflict. Tests: `tests/intake/test_rule_11.py::test_rule_11_*` for the path.
- **12 (An instance holds only its own client's secrets).** Doesn't apply: the path reads no
  secret from a store. The token arrives with the request, and the checker is built for one
  instance.
- **21 (Work never waits silently; a retry is safe).** The same request sent again, before or after
  the work moves, is stored and adds nothing. The time limit before the first step is under
  concerns.
- **23 (A secret never appears in a log or the record).** The token is never kept, logged, or
  repeated. `Request` hides it from `repr`, a checker's reason is scrubbed, and a raised error is
  named by type only. A secret's shape, or the token itself, in the text or the name is refused and
  not repeated. Tests: `tests/intake/test_rule_23.py::test_rule_23_*` for the path, including a
  PostgreSQL row check. The path adds no logging.
- **24 (An exposed secret is dealt with at once).** Its test is step 6's, as the handoff says. Here,
  a secret's shape in a request is refused, never stored.
- **28 (SDS only adds to the record).** The path only reads entries and adds one. An AST test shows
  it calls nothing else on the record. A correction is a new request under a new name. Tests:
  `tests/intake/test_rule_28.py::test_rule_28_*` for the path.
- **30 (Everything from outside is checked before it's used).** The token is checked, then each
  field, then what the record can't keep, all before `record.add`. A spy record shows that refused
  requests never reach it. Tests: `tests/intake/test_rule_30.py::test_rule_30_*` for the path.
- **35 (The Warden's stop outranks everything).** The path acts on nothing beyond the record entry.
  The conveyor's first step still asks the Warden's stop before it moves the work.

Build qualities:

1. Every fact has one home: the shared checks are in `keeping`, and the request's name is held once
   as the entry's `work`.
2. Three answers, each with its reason; an unreached record gives couldn't check, never stored.
3. Each module does one job and is under 230 lines.
4. Both the path and the checker are stated as protocols, and `request_conformance` checks the path.
5. Tests run against both records, with the merged checker and keys made at run time.
6. Nothing dead stays: the door's old helpers were moved, not copied.
7. The area's statement and the docstrings say what the code does.
8. No standard was turned into a checked one by this piece.

## Standards followed

- **Code Brain 4 (BLOCK): never swallow an exception silently.** Each broad `except` returns couldn't
  check or a named refusal and carries an inline reason. A record failure is never stored. Nothing
  logs, as at the other door.
- **Code Brain 5 (BLOCK): never log secrets.** No answer or message repeats the token or the typed
  text, and the path doesn't log. Tests check the answer's `repr`, `caplog`, the stored entries, and
  the PostgreSQL row.
- **Code Brain 3 (BLOCK): structured JSON logs.** Doesn't apply: the piece adds no logging.
- **Roads `secrets-handling`, `db-access`, and `auth`.** These have no rules. The token is a
  `SecretValue` throughout, and the record is reached only through its `Record` contract.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`.** Ruff lint and format and the
  type check pass. `make check` is the gate. Behavior is tested on both the in-memory and the
  PostgreSQL record, and mutations show the tests catch breaks.
