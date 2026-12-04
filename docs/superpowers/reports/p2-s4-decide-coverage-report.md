Outcome: done

# Report: Decide matches a directive or a house rule for work that came in because something happened (D-118, piece 3a)

Worker W-424. Branch `hq/p2-s4-decide-coverage`, PR #63 (not merged). Based on `374963b`; `origin/main`
was still `374963b` when I fetched and merged before the final push.

## What I built

For the door "something happened", `DecideStage` decides from what covers the stored version's kind
of change, through `sds.members_and_directives.coverage.what_covers`.

- `DecideStage` is a keyword-only frozen dataclass. It gains two fields with defaults, so
  `DecideStage()` still constructs:
  - `kinds: frozenset[KindOfChange] = frozenset()`: the kinds SDS's code declares.
  - `reads: ReadsWhatsKnown = NothingStored()`: a reader that takes the version's client and member
    names, and gives back `(Member, Known)` or `Unread`. The default reader answers
    `Unread("no directives are stored")`.
- `src/sds/decide/whats_known.py` (new) holds the `ReadsWhatsKnown` `Protocol` and `NothingStored`.
- In `stage.py`, `run` reads the door first, and then the stored version. The version's writer must
  match the door: a module at "something happened", and a model or the Warden at "someone asked".
  A mismatch raises `VersionNotOfTheDoorError`. At "something happened" the stage checks these in
  order:
  1. Any `Answered` entry in the record raises `AnsweredAtThisDoorError` (choice 4).
  2. A kind not in `kinds` raises `UndeclaredKindError`. The reader isn't called.
  3. The reader's answer is checked before use. `Unread` is couldn't check. So is an answer that
     isn't a `(Member, Known)` pair, and a `Member` whose client or member name isn't the version's.
     `what_covers` can't catch that last case, so a directive of another member's would otherwise
     cover.
  4. `what_covers` gives one of three answers. `COULDNT_CHECK` raises `CouldntCheckError` with its
     reason. `NOT_COVERED` goes through the same `_call_the_client` that requests use, so
     `APPROVAL_CALL` and `ReplyIsNotAnApprovalError` hold here too. `COVERED` gives `Outcome.DONE`
     with one `APPROVED_BY` fact. The fact is `A_HOUSE_RULE` when any house rule covers, and
     `A_DIRECTIVE` otherwise.
- The covered line reads, for example: `proposal version 1 (sha256:…) is covered by a directive for
  'a-kind', house rule 7`. It names the number, the computed fingerprint, each covering directive's
  kind, and each covering house rule's number. It holds no text from the version or the fact.
- The asked-for path is unchanged. It never reaches the reader or `what_covers`.
- `SomethingHappenedNotSettledError` is deleted. The module docstring of `stage.py` and the "Takes
  in" and "Gives out" sections of `decide/__init__.py` say what the stage does now.
- Decide reads the door from `place.door` directly, and no longer through `answering.door_refusal`.
  The message for a door that can't be read is unchanged. `door_refusal` stays in `answering.py`,
  which still uses it to refuse answers at this door.

## Tests and checks

| What | Result |
|---|---|
| New tests run before the code existed | collection error: `AnsweredAtThisDoorError` couldn't be imported |
| `tests/orchestrator/decide` after the code | 84 passed |
| `make check` with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_424` on `4f93c86` | `all checks: passed`. Lint, format, and types passed (359 Python files). `tests: passed (5190 tests collected, 5190 passed)`. `recorded failures: 0 failed`. Areas, words (368 files), secrets, and secret files passed. |
| Earlier `make check` run | `words: failed` on one word in a fixture's made-up text. I reworded the text, and the later runs passed. |
| Collected tests | 5,159 at `374963b`; 5,190 after. All 31 added are in `tests/orchestrator/decide/something_happened/`. None removed. |
| `code-standards risk --repo .` | `normal`, so no vendor review was needed |
| `/code-review` (medium) on `origin/main...HEAD` | 4 nits; none needed a change (see the self-review section) |
| CI on PR #63, run 47353125834 on `2580003` | passed. `tests: passed (5190 tests collected, 5190 passed)`, `recorded failures: 0 failed`, words and secrets passed, `all checks: passed`. The tests check took about 6m10s (14:22:25 to 14:28:35 UTC), and the job took 6m49s. The commit that fills in this row changes only this report, and CI runs again on it. |
| Final local `make check`, on `2580003` | `all checks: passed`, with `tests: passed (5190 tests collected, 5190 passed)` and `recorded failures: 0 failed` |

### Mutations

I ran each mutation on a scratch copy of the committed tree in `/tmp`, so the worktree didn't change.

1. Couldn't check treated as not covered (the `COULDNT_CHECK` raise deleted, so the answer falls
   through to the call). This fails
   `test_the_door.py::test_a_part_of_whats_known_that_cant_be_read_is_couldnt_check` for
   `directives`, `house_rule_kinds`, and `turned_off`.
2. "A directive" given when a house rule also covers (`A_DIRECTIVE if kinds else A_HOUSE_RULE`).
   This fails
   `test_rule_31.py::test_rule_31_when_a_directive_and_a_house_rule_both_cover_its_a_house_rules`.

The unchanged copy passed all 84 tests in the directory.

### Where each `## Tests` item is proven

All the following are under `tests/orchestrator/decide/something_happened/`, unless the item names
another file:

- **A covering directive, a covering house rule, and both covering:** the three first tests in
  `test_rule_31.py`. Covered work going on to Make with its done line is in `test_rule_6.py`.
- **Not covered:** `test_rule_2.py` covers the call to the client and each wait that alerts.
  `test_rule_31.py` adds a directive for another kind and a house rule turned off, which cover
  nothing.
- **Couldn't check:** in `test_the_door.py`, the default reader, each `Unread` part of `Known`, a
  reader that answers `Unread`, a reader answer of another shape, and a member that isn't the
  version's.
- **Raised by name:** in `test_the_door.py`, an undeclared kind, a version by a model or the Warden
  at this door, and a version by a module at the door "someone asked". Also an `Answered` entry at
  this door, before the stage first runs (covered and uncovered) and after the call.
- **A request, with a directive for its kind:** `test_rule_7.py`. The reader is `FailsIfRead`.
- **Running again:** `test_rule_21.py`. The same given gives the same result, covered and not. A
  covered step adds no second line, and an uncovered step adds no second call.
- **`test_the_stage.py`:** the test that expected `SomethingHappenedNotSettledError` now expects
  `CouldntCheckError` naming "proposal version". Its setup stores no version, so that's the error
  this piece gives for it.

## Files changed

- `src/sds/decide/stage.py`
- `src/sds/decide/__init__.py` (docstring only)
- `src/sds/decide/whats_known.py` (new)
- `tests/orchestrator/decide/conftest.py`: new fixtures only. They add `KIND`, `OTHER_KIND`,
  `KINDS`, `THE_MEMBER`, `directive`, `known`, `Reads`, `FailsIfRead`, `Happening`, and the
  `happening` fixture. The imports grew to serve them.
- `tests/orchestrator/decide/test_the_stage.py`
- `tests/orchestrator/decide/something_happened/` (new): `test_rule_2.py`, `test_rule_6.py`,
  `test_rule_7.py`, `test_rule_21.py`, `test_rule_31.py`, and `test_the_door.py`
- This report

## Self-review

I reviewed the four `/code-review` nits against the code:

1. "`door_refusal` is dead code." It isn't: `answering.version_to_answer` calls it.
2. "A reader that raises escapes as a raw error." Decide doesn't catch it. The conveyor turns any
   raise into `StageRaisedError`, which names the stage. Catching it here would mean guessing which
   errors are couldn't check. I list this as a concern for the real reader.
3. "Any `Answered`, in any round, raises." Choice 4 asks for an error by name whenever the record
   holds an answer for this door, so raising on any `Answered` is the conservative reading.
4. "The line's order of directives and rules might vary." `what_covers` builds `by` from a tuple of
   directives and from `HOUSE_RULES` in order, so the order is fixed for the same given. The kind
   names come from `kinds`, which code declares, and not from the module's text.

## Small choices I made

- I named the reader `ReadsWhatsKnown`, with its method `read(client, member)`. I named the
  default reader `NothingStored`.
- `VersionNotOfTheDoorError`'s message names the writer by `ActorKind`'s value, for example "is by
  a module, and the work came in because someone asked". A test asserts the wording.
- The new errors are `VersionNotOfTheDoorError`, `UndeclaredKindError`, and
  `AnsweredAtThisDoorError`.
- The reader's answer counts as couldn't check when its shape is wrong, or when its member isn't
  the version's. Rule 30 asks for that check; HQ didn't name it.
- In `test_the_stage.py` I renamed the test to
  `test_work_that_something_happened_to_start_with_no_version_is_couldnt_check`, and its docstring
  now says no version is stored. That goes past "assertions only": the old name named a deleted
  error.
- The rule tests are in a new sub-directory, `something_happened/`. The `test_rule_*.py` files in
  `tests/orchestrator/decide/` aren't on my list of files to change.

## Concerns

- `src/sds/decide/answering.py`'s docstring still says D-118 is open ("Work that came in because
  something happened has no proposal version"). That isn't true after #61 and this piece, but
  `answering.py` is outside my files. Piece 3b changes that file, and could fix the docstring then.
- The `Protocol` doesn't say what a reader does on failure. A real reader that raises gives a
  `StageRaisedError`, and not couldn't check. The piece that stores directives can catch its own
  store's errors and answer `Unread`.
- I put three throwaway files directly in `/tmp`, not in a new directory: two `make check` logs
  (`/tmp/w424-check.log` and `/tmp/w424-check2.log`) and a copy of `stage.py` used for the mutations
  (`/tmp/stage.orig.<pid>`). The scratch tree is `/tmp/w424-mut.KRT1`. I made all of them, and none
  holds a secret.
- `src/sds/propose/stage.py` and `propose/__init__.py` still say Propose's input for work that
  something happened to start isn't settled. That's out of my scope, and W-423 or piece 2b may
  change it.

## Rules followed

- **1 (No change without a decision):** a done line comes only from a covering directive or house
  rule. Not covered calls the client. Couldn't check raises.
- **2 (SDS acts alone only where something covers):** not covered goes to `APPROVAL_CALL`. Each
  wait is an alert (`something_happened/test_rule_2.py`).
- **7 (Only the client approves the client's work):** asked-for work is still asked of the client.
  Decide never reads directives for it (`something_happened/test_rule_7.py`). Decide doesn't change
  a directive.
- **8 (House rules):** a covering house rule approves as `A_HOUSE_RULE`, even when the client's
  directive also covers.
- **31 (An approval is proven, and says what kind):** a machine's approval says "a directive" or "a
  house rule", never the client. The line names the version and its computed fingerprint, and what
  covered it.
- **5 (The flow runs one way):** Decide adds nothing that returns work to it. Covered work moves on
  to Make.
- **6 (Every stage is accounted for):** covered work reaches Make with a done line that names what
  approved it (`something_happened/test_rule_6.py`).
- **21 (Work never waits silently, and a retry is safe):** the uncovered wait is an alert. The
  stage gives the same result for the same given, and running a step again adds nothing twice
  (`something_happened/test_rule_21.py`).
- **30 (What arrives from outside is checked):** the version's kind is checked against declared
  kinds. Its writer is checked against the door. The reader's answer is checked for shape and
  member before use.
- **11 (The record names who acted):** the line's `APPROVED_BY` fact names the approval's kind. The
  stored version's writer must be a module at this door.
- **28 (SDS only adds to the record):** the stage only gives back an outcome. The conveyor adds it.
- **23 (Secrets):** no secret is read or written. The line holds no value from the fact.
- **24 (An exposed secret is dealt with at once):** doesn't apply. This piece rotates nothing,
  although a house rule 1 covering a kind approves it the same way.
- **35 (The Warden's stop):** unchanged. The conveyor checks the stop before any stage runs.

## Build qualities

1. **One home:** the house rules stay in `HOUSE_RULES`, coverage in `what_covers`, and the call in
   `_call_the_client`. Requests and this door share the call. No real kinds are added to `src/`.
2. **Couldn't check isn't "fine":** every unreadable input raises `CouldntCheckError`, never a call
   and never a done line. Mutation 1 shows the tests catch the difference.
3. **One part, one job:** the stage decides. The `Protocol` names the reader's contract. Coverage
   stays in `members_and_directives`.
4. **A stated contract:** `ReadsWhatsKnown` is a `Protocol`, and pyright checks it. The stage
   checks the reader's answer at run time.
5. **Tests prove behavior, and run:** 31 new tests run through the real conveyor. Two mutations
   each fail a test.
6. **Nothing dead stays:** `SomethingHappenedNotSettledError` and its imports are gone. Decide's
   import of `door_refusal` and `CouldntRead` went with it.
7. **Documents say what the code does:** the docstrings of `stage.py` and `decide/__init__.py` say
   it. `answering.py`'s docstring is listed under concerns.
8. **Standards checked by a machine:** `make check` passed, including words and secrets.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** no `except` in this change.
  `what_covers`' couldn't check is raised as `CouldntCheckError` with its reason.
- **Code Brain 5 (never log secrets or full bodies):** there is no logging. The line names the
  version, its fingerprint, and what covered it, and nothing from the fact.
- **Code Brain 3 (structured JSON logs):** doesn't apply, because this piece adds no logging.
- **`linting-formatting`:** Ruff check, Ruff format, and pyright pass through `make check`. No
  suppression comments were added.
- **`ci-gate`:** `make check` passed locally. CI on PR #63 is reported in the table of tests.
- **`testing-strategy`:** the tests came first and failed at collection. They run through the real
  conveyor, with made-up kinds, members, and directives, and no real credential.
