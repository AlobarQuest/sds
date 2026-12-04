Outcome: done

# Report: the "add an answer" path and its entry (p2-s4-add-an-answer)

Worker W-413, branch `hq/p2-s4-add-an-answer`, from `753a097`, with `origin/main` (`33a8505`, sds #50) merged in.

## What I built

- **`Answered`**, a new entry kind in `src/sds/orchestrator/entries.py`, with its two answers in
  `Answer` (`APPROVE` is "approve", `REFUSE` is "refuse"). A person at the client only (`by_whom`)
  adds it, at Decide only. It holds the proposal version's `number`, its `fingerprint` (a
  `Fingerprint`), the `answer`, and an optional `reason` (None, or text that isn't blank). Its
  `name` is the number, as HQ chose, so the record's key refuses a second, different answer to the
  same version, and the same answer again is a repeat that adds nothing. No migration was needed.
- **Its body** in `src/sds/record/bodies.py` (`KINDS`): the fingerprint's hex, the answer's value,
  and the reason or null. The number is the entry's name, read with `int`, as `Proposed` reads its
  own. `samples.py` gains two answers, one refusal with a reason that holds every awkward
  character, and one approval with no reason, so each record test reads and screens them.
- **`src/sds/decide/answering.py`**: which work the client may answer, read from the record only.
  `version_to_answer` reads Intake's door (couldn't check when it can't be read; refused for work
  that came in because something happened), the round the work came to Decide in, and the stored
  `Proposed` of that number in that round. `refusal_to_answer` refuses work that's stopped,
  cancelled, finished, not at Decide in that round, or whose Decide already has its line.
  `standing_of` judges an answer from the entries that come before it in the record.
- **`src/sds/decide/add_an_answer.py`**: the path, `add_an_answer(record, checker, arrived)`,
  shaped like `cancel_my_work`. In order, it checks:
  1. The token (D-106's four checks through the existing `ChecksALogin` and `who_asked`).
  2. The arrival's fields, with the same caps and screen as `Requested.text` for the reason.
  3. One record read.
  4. The version and its fingerprint: the path computes the fingerprint from the stored
     `Proposed` and refuses by name one that differs from the arrival's.
  5. What the record already holds under the answer's key, then whether the work may be answered.

  Then it calls `record.add`, reads the record again, and answers from what it holds.
- **Four new `Refusal` members** in `src/sds/intake/answers.py`: `NOT_AN_ANSWER`, `CANT_ANSWER`
  (its detail is a `CantAnswer` reason), `NOT_THE_VERSION`, and `ANOTHER_ANSWER`.
- **The Decide area's statement** says what it takes in: the client's answer on a proposal
  version, by this path. It keeps the sentence that what it gives out when nothing approves isn't
  settled.
- **Rule 11's kind count** goes from 11 to 12, as pre-authorized.

## Choices I made (the model leaves them open)

- **Home: `src/sds/decide/`**, as HQ chose. It imports from the orchestrator, intake, propose, and
  record areas. Nothing imports `sds.decide`, so there's no cycle.
- **The door comes from Intake's line** (`place.door`, the one home that `cancelling.py` also
  reads), not from looking for a `Requested` entry. A door that can't be read is couldn't check.
  A work at Decide with a stored proposal version always has a request, because Propose writes a
  version only from one (`request_of`).
- **The round** is the one the work last came to Decide in (its latest `Moved` to Decide). The
  path looks for the `Proposed` of the arrival's number in that round. `Place.proposed` is set only
  while the work stands at Propose, so the path reads the entries itself.
- **The arrival's fingerprint is a `Fingerprint`**, not text. Whoever builds the arrival (later,
  the HTTP route) parses what the client sent. The path checks its type.
- **The number** must be an `int` (not `bool`) from 1 to 2^63 − 1. Python can't turn a number past
  4,300 digits into text, and the entry's name is the number as text.
- **A reason is None or text that isn't blank.** A blank reason is refused by name, and never
  trimmed or read as none. "The same answer again" then has one meaning: the same version,
  fingerprint, answer, reason, and person.
- **One judgement, before and after the add.** If the record already holds an answer under this
  key, and it equals this one, the answer is stored, and nothing is added. That holds even after
  the work has moved on, so a retry is always safe (rule 21). If the held answer differs, the
  answer is refused as `ANOTHER_ANSWER`. In both cases, whether the earlier answer had effect is
  judged from the entries before it. After the add, or after the record refuses it as a conflict,
  the same judgement runs on the re-read. An answer added after Decide's line, a stop, or a cancel
  stays in the record with no effect, and is refused by name, as a cancel that loses its race is.
  A record that doesn't hold the answer after the add gives couldn't check.
- **The reason's cap** is `REQUEST_TEXT_BYTES`, imported from `sds.intake.add_a_request`, where it
  lives. I didn't move it: an import keeps one home without touching that file.

## Tests and checks

- Tests written first: all of `tests/decide/`, `tests/record/test_answered.py`, the changes to
  `tests/record/test_rule_23.py`, and the count in `tests/orchestrator/test_rule_11.py`. They
  failed before the code: collection stopped at `ModuleNotFoundError: No module named
  'sds.decide.add_an_answer'`.
- The rule tests are `tests/decide/test_rule_7.py`, `test_rule_11.py`, `test_rule_21.py`,
  `test_rule_23.py`, `test_rule_28.py`, `test_rule_30.py`, and `test_rule_31.py`.
  `test_add_an_answer.py` holds the three answers, the order, item 4's refusals, and the races.
  `test_with_the_login_checker.py` runs the real login checker and the PostgreSQL record. On
  PostgreSQL, two different answers to one version leave the first. The record refuses the second
  add by its key, and the fingerprint is computed from the `Proposed` read back.
- **Three mutations**, each run on a scratch copy of the tree (not in place) against
  `tests/decide`:
  1. Skipping the fingerprint compare: 4 failed, including
     `test_rule_31_a_fingerprint_that_doesnt_match_is_refused`.
  2. Storing an answer for a refused token, as an invented person: 7 failed, including
     `test_rule_7_a_refused_token_adds_no_entry` and
     `test_an_expired_token_is_refused_and_answers_nothing`.
  3. Allowing a different second answer (always stored): 6 failed, including
     `test_a_different_second_answer_is_refused_and_the_first_stands` and the PostgreSQL test.
- Collected tests: 4,654 at `753a097` and 4,798 on this branch before the merge. After merging
  `33a8505` (sds #50, 4,843 on main), 4,987: 144 new.
- `make check`, with `SDS_TEST_DATABASE` naming my own database, `sds_test_hq_w_413`:
  - First run, on `1c88315`: failed on `words` ("carry" in the Decide statement) and on `lint`
    inside `test_make_check.py`'s copies of the tree. Ruff had sorted `sds.decide` as an outside
    package, because I ran its fixer before the module existed, and its cache hid that from my
    local lint run. Fixed in `b341a22` (the word is "holds"; the imports were re-sorted with
    `--no-cache`).
  - Second run, after merging `33a8505`: `all checks: passed`. Its lines: `lint`, `format`,
    `types` passed (332 Python files); `tests: passed (4987 tests collected, 4986 passed`, the one
    other being rule 2's listed test; `recorded failures: 1 failed`, rule 2's only;
    `areas: passed`; `words: passed (341 files)`; `secrets: passed`; `secret files: passed`.
- CI on PR #52, run `47264362442` on `348cd02` (the code as it stands; later commits change only
  this report): `all checks: passed`, 4,987 collected. The tests check took
  **14m23s** (from `types` at 04:09:18 to `tests` at 04:23:41 UTC), and the job took 15m2s. Main's
  latest run (`47261815082`, 4,843 collected) took 13m21s for the tests check. That's 37 seconds
  under the 15-minute revisit line. See Concerns.
- `/code-review` (medium): no bugs. It gave three nits, none of which needed a change:
  - That `version_to_answer` doesn't check the `Proposed`'s stage. `Proposed` refuses any stage
    but Propose.
  - That equality includes `at`. `Entry.at` is `compare=False`, and
    `test_rule_21_the_same_answer_later_with_another_time_adds_nothing` covers it.
  - That `ANOTHER_ANSWER` doesn't say what the first answer was. That's by design: no answer
    repeats what the record holds.
- `code-standards risk`: `high-risk`, matched rule `auth` on
  `tests/decide/test_with_the_login_checker.py`.
- `vendor-review`: **not approved.** The review is complete for the seats that ran, Claude and
  Codex; agy is off by configuration. The Claude seat was my own review of my own diff, and it
  approved. Codex gave `needs-attention` with one kept finding (medium): an answer stored in
  an earlier Decide round can't be resolved on a retry once the work comes to Decide again.
  Labelled **cited, not reproduced**. Work never comes to Decide a second time: a new round starts
  at Make (`next_move.py`, `MoveTo(Stage.MAKE, place.round + 1, ...)`), and rule 5 says nothing
  returns to Decide. My reproduction (`repro/test_decide_once.py` in the review directory) runs a
  work whose Verify always fails. It shows more than one round, and exactly one `Moved` to
  Decide. It passed, so I changed no code. If a later piece ever brings work back to Decide, the
  arrival would need the round. No findings were dropped. The review ran on `1c88315`. The later
  commit `b341a22` only re-sorts imports in five test files and changes one word in the Decide
  statement, so I didn't run the review again.

## Files changed

`src/sds/decide/__init__.py`, `src/sds/decide/add_an_answer.py` (new),
`src/sds/decide/answering.py` (new), `src/sds/intake/answers.py`,
`src/sds/orchestrator/entries.py`, `src/sds/record/bodies.py`, `src/sds/record/samples.py`,
`tests/decide/` (new: `conftest.py` and nine test files), `tests/orchestrator/test_rule_11.py`
(the count only), `tests/record/test_answered.py` (new), and `tests/record/test_rule_23.py`.

`secret_samples.py` and `conformance.py` needed no change. The conformance points already run
every kind from `every_kind`, so they now add, repeat, and screen the two answers.

## Self-review

- The path adds one entry or none, and never edits or removes one.
- Every record error gives couldn't check, naming the error's type only. A conflict gives the
  re-read's answer.
- No answer repeats the token, the reason, or the work's name. The tests cover stored, each
  refusal, and couldn't check, and the arrival's `repr` hides the token and the reason.
- `tests/record/test_rule_23.py` changed in two ways:
  - Its `FIXED` set gains `Answer`'s values.
  - `texts_of` skips a `Fingerprint`, whose text is hex that's checked when the fingerprint is
    made, so it can't hold a secret's shape and can't be rebuilt holding one. The "every string a
    row holds" test counts a fingerprint's hex as given.

## Concerns

- **The tests check's time in CI is 14m23s, near the 15-minute revisit line,** against 13m21s on
  main's latest run. I didn't measure where the extra minute goes, and one run on each branch
  can't separate it from the runner's own variance. One cause to check: the two sample answers in
  `every_kind` pass through every record test that walks it, on PostgreSQL too, including rule
  23's test that tries each secret's shape in every string.
- **Departures from the handoff's literal text, for HQ to confirm:**
  - The same answer sent again is stored with no second entry even after the work has left
    Decide, though item 4 refuses work at any other stage. A held answer equal to the arrival is
    judged by the entries before it, so a retry is always safe (rule 21). A new or different
    answer to work that has left Decide is refused.
  - The door is read from Intake's line (`place.door`), not from a `Requested` entry, which item 4
    names. The reasons are in "Choices I made".
  - In `src/sds/intake/answers.py`, besides the four new `Refusal` members, `Refusal`'s docstring
    now names an answer and `CantAnswer`.
- **Review scope.** I ran `/code-review` as `main...HEAD` while my local `main` was stale, so its
  diff had 66 files, this branch's 20 among them. It also ran before `b341a22`, which only
  re-sorts imports and changes one word.
- **A path outside the setup's rule.** The first `make check` log was a bare file,
  `/tmp/w413-check.log`, not in a new `/tmp` directory. Later runs used new directories.
- **The review directory.** The handoff asks for the `vendor-review` directory under the worktree,
  but `review-prepare` refuses any `--out` inside the repository ("--out must be outside the
  repository"). I used a new directory, `/tmp/w413-review.rWhL`, which the handoff's setup allows
  for throwaway paths.
- **For the next piece (Decide joined to the conveyor).** An `Answered` that comes after Decide's
  line, a stop, or a cancel in the record has no effect. A reader must judge an answer by the
  entries before it, as `sds.decide.answering.standing_of` does. Reusing it keeps one home.
- **A cancel after an answer.** A cancel added after an approval at Decide, but before Decide's
  line, wins as cancels do today. That's `place.py`'s rule, not this piece's.
- **Rule 24** (an exposed secret dealt with at once) isn't met here. A reason holding a secret's
  shape, or the token, is refused and never stored or repeated, but nothing rotates it or tells
  the client. Intake's request path does the same. Rotating on exposure is outside this handoff.
- **The "add an answer" path has no HTTP route** yet, as the handoff says. When the route is built,
  it must parse the client's fingerprint text into a `Fingerprint`, refusing it by name if it
  isn't one.

## Rules followed

- **1** (no change without a decision): the path records the client's explicit answer on one
  version. It approves nothing by itself, and moves nothing.
- **2** (SDS acts alone only where something covers it): the path acts only on the client's
  checked answer. Rule 2's listed recorded failure is unchanged.
- **5** (the flow runs one way): only work standing at Decide, with no line there yet, can be
  answered. Nothing moves the work back.
- **6** (every stage is accounted for): Decide's done line isn't written here; that's the next
  piece. The answer is an entry at Decide that names the client.
- **7** (only the client approves the client's work): the token check is the tie. The entry's `by`
  is the person the checker names, with no second compare.
  `tests/decide/test_rule_7.py` covers a refused token, a token that can't be checked, and the
  checker's person. It also covers another login of the client, as the checker names it.
- **8** (house rules): no answer can be given to work that came in because something happened, so
  none touches what a house rule covers. Directives and house rules at Decide wait on D-118.
- **11** (the record names who acted): `Answered` is by a person at the client only, and the path
  names the checker's person. `tests/decide/test_rule_11.py` covers this, and
  `tests/orchestrator/test_rule_11.py` counts 12 kinds.
- **12** (an instance holds only its own client's secrets): the path holds no secret but the
  token, which it hands to the checker and drops.
- **21** (work never waits silently; a retry is safe): the same answer sent again is stored with no
  second entry, also after the work moves on (`tests/decide/test_rule_21.py`). Reminders and
  expiry are left out, as the handoff says.
- **23** (a secret never appears in a log or the record): a reason or name with a secret's shape,
  or holding the token, is refused. No answer repeats the token, the reason, or the name, and the
  arrival's `repr` hides the token and the reason (`tests/decide/test_rule_23.py`). The record's
  own screen covers the new kind (`tests/record/test_rule_23.py`).
- **24** (an exposed secret is dealt with at once): see Concerns. A secret in a reason is refused
  and never kept; nothing here rotates it or tells the client.
- **28** (SDS only adds to the record): the entry is only added. A different answer to one version
  is a conflict that the record refuses by its key (`tests/decide/test_rule_28.py`, and the
  PostgreSQL tests).
- **30** (everything from outside is checked): each field is checked by type and cap before the
  record is read, and refused by name, never by value (`tests/decide/test_rule_30.py`).
- **31** (an approval is proven and tied to a fingerprint): the entry names the proven person, and
  the fingerprint computed from the stored version. A mismatched fingerprint is refused as
  `NOT_THE_VERSION` (`tests/decide/test_rule_31.py`).
- **35** (the Warden's stop outranks everything): the path doesn't move work. A stopped work can't
  be answered.

### Build qualities

1. One home: the caps, the screen, the token check, and the door are reused, not copied
   (`REQUEST_TEXT_BYTES`, `keeping.py`'s helpers, `place.door`, and `CouldntRead`).
2. Couldn't check is never fine: an unreadable door, record, or login, and a record that doesn't
   hold the answer after the add, each give couldn't check.
3. One part, one job: the judgement is in `answering.py`, and the path is in `add_an_answer.py`.
4. A stated contract: the path's three answers reuse `IntakeAnswer`, and the record's conformance
   points run the new kind.
5. Tests prove behavior: three mutations each failed tests.
6. Nothing dead: every new function is called.
7. The Decide statement says what the code takes in now, and nothing more.
8. Checked by machine: `make check` runs every test here.

## Standards followed

- **Code Brain 4** (never swallow an exception silently): each `except` in the path has an
  inline reason. It answers couldn't check with the error's type, or a refusal by name. A
  conflict is answered from the re-read.
- **Code Brain 5** (never log secrets or tokens): the path logs nothing. No answer repeats the
  token, the reason, or the work's name, and the tests check `caplog` too.
- **Code Brain 3** (structured JSON logs): not applicable. This piece adds no logging.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`**: Ruff lint, format, and types pass
  in `make check`. Tests were written before the code, and mutation runs show they bite.
