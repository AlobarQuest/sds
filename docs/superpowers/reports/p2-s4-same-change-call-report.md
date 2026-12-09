Outcome: done

# Report: the same-change comparison of two rounds, and its call

Handoff: `~/Projects/sds-hq/state/handoffs/p2-s4-same-change-call.md`. Branch `hq/same-change-call`, from
`origin/main` at `5b9485e`, with `origin/main` at `eb7e058` (sds #124) merged before the final push.
PR: https://github.com/AlobarQuest/sds/pull/125 (open, not merged).

## What I built

- `src/sds/modules/github/same_change.py`: the pure comparison. `compare(accepted, rebuilt)` takes two
  `lines_changed` reads and gives a `SameChange` whose `answer` is a `Compared`: `THE_SAME` ("the same"),
  `DIFFERENT` ("different"), or `COULDNT_CHECK` ("couldn't check"). Only couldn't check holds a reason, and
  `__bool__` raises on both the enum and the answer, as `answers.Read` and `GitHubAnswer` do.
  - The same only when `accepted.value == rebuilt.value`: the tuples of frozen `FileChange`s compare status,
    path, a rename's old path, and every line in order, context lines and hunk markers included.
    `lines_changed` sorts files by path, so the order is the reader's, not a caller's. What each read was
    `asked` doesn't count (it names the commits, which always differ).
  - Couldn't check, in this order: either read isn't the answer (`NOT_READ`); either read holds a `copied`
    file (`COPIED`); either read holds no file (`NO_FILES`). Each reason is a fixed constant; the incoming
    read's `asked` and `reason` are never passed through.
- `src/sds/modules/github/same_change_call.py`: the call, shaped as `files_changed_call.py`, under
  `files_changed_call.MODULE` (named in the docstring; no second constant).
  - `Rounds`: a frozen dataclass of the four commits (`accepted_base`, `accepted_commit`, `rebuilt_base`,
    `rebuilt_commit`). Its `__post_init__` checks each with `a_commit` and refuses two equal pairs with
    `ValueError`. It's the one home for that check, used by `ask`, `asked`, `reply`, and `read_reply`.
  - `ask(rounds)` and `asked(text) -> Rounds`; `reply(rounds, compared)`, which writes the four commits and
    `answer` by its value, and nothing else; `read_reply(text, rounds) -> SameChange`, strict, with fixed
    reasons. A reply of couldn't check reads back as couldn't check with `COULDNT_READ`.
- `src/sds/modules/github/__init__.py`: two lines, one each for `same_change` and `same_change_call`.
- `src/sds/modules/__init__.py`: one sentence under "Gives out".
- Tests: `tests/modules/github/test_same_change.py` and `tests/modules/github/test_same_change_call.py`,
  committed failing (`99d6e13`) before the code (`36f10ac`). The code commit also changed the tests: a
  `COMMITS` tuple for the four commits, Ruff's formatting, and two tests removed that passed a wrong
  type on purpose (see the small choices). The answering side is built only in the call
  test file (`answering`): `asked`, `lines_changed` twice through the existing fake GitHub in
  `tests/modules/github/conftest.py`, `compare`, then `reply`.

### Small choices I made

- Names: `Compared` (the enum), `SameChange` (the answer), `compare` (the function), `Rounds` (the ask's
  four commits), and the reply keys `accepted_base`, `accepted_commit`, `rebuilt_base`, `rebuilt_commit`,
  `answer`. The ask and reply are flat objects, not nested, so the strict key-set check stays one line.
- `Compared` is its own enum, not `sds.checks.result.Answer` or `answers.Read`, for the reason
  `answers.py` gives: "the same" is neither passed nor "the answer".
- Reasons: "a round's line-by-line changes weren't read", "a round copies a file, and a copy's source
  isn't kept", "a round changes no file", and for a reply of couldn't check "the GitHub module couldn't
  check whether the change is the same".
- `read_reply` checks the answer before the commits, as `files_changed_call._paths_in` does, and a reply
  naming two equal pairs is couldn't check with its own reason.
- `SameChange` doesn't check at run time that `answer` is a `Compared`: Pyright covers it, and a test of it
  can't be written without a suppression or a cast (the types check refuses a wrong-typed argument).
  `GitHubAnswer`'s same check has no test either.

## Tests and checks

- `make check`, locally on the tree merged with `eb7e058`: `all checks: passed`, with lint, format, types, tests,
  `recorded failures: 0 failed`, `areas`, `words`, `secrets`, `secret files`, and `pins` each passed.
- Collected tests: 9,251 at `5b9485e`; 9,259 at `eb7e058` (sds #124 added
  `tests/orchestrator/retry/test_the_clock.py`, 8 tests); 9,334 on this branch after merging
  `eb7e058`, the same count locally and in CI. That's 75 new: 25 for the comparison and 50 for the call.
  Before the second merge, this branch collected 9,326 locally.
- CI: `make check` passed on every run. The first run (48395124977), which GitHub merged with
  `eb7e058`, took 5 min 56 s in the tests check (from `types: passed` at 20:14:05.8 to `tests: passed`
  at 20:20:02.1). After I merged `eb7e058` into the branch, the run for `9496fef` (48398772836) took
  7 min 39 s in the tests check (20:32:52.1 to 20:40:30.8), and 8 min 25 s for the job. Later commits
  change only this report; their runs are on the PR.
- `recorded failures: 0 failed`; `recorded_failures.toml` is unchanged and empty.
- Mutations, each applied alone and run against the two new test files. I restored each file from a
  copy, and the 75 new tests passed again:
  1. Drop context lines before comparing (compare each file's status, paths, and its lines without those
     starting with a space): fails `test_a_change_to_any_part_of_a_file_reads_different[a different
     context line]`, `[a hunk marker in another place]`, and
     `test_the_module_answers_from_two_line_by_line_reads[different]`.
  2. Treat `copied` as any status (`change.status == COPY and False`): fails
     `test_a_copied_file_on_either_side_is_couldnt_check` for all three cases.
  3. Let `read_reply` accept another rebuilt commit (skip the commit check when the rebuilt commit
     differs): fails `test_a_reply_naming_another_commit_is_couldnt_check[rebuilt_commit]` and
     `test_a_reply_for_the_rounds_the_other_way_round_is_couldnt_check`.
- `uv run --project ~/Developer/code-standards code-standards risk --repo .`: `normal`, so
  `vendor-review` wasn't required and didn't run.
- `/code-review` (medium) on `origin/main...HEAD`: two nits, neither applied.
  1. "A file with no patch lines compares the same." It isn't reachable: `reader._file_change` makes a
     file without `patch` couldn't check, and an empty patch fails its "starts with a hunk header" check,
     so every `FileChange` from `lines_changed` has at least one line. The finding does point at a real
     limit; see the concerns.
  2. "Check `type(said) is str` before the lookup." The lookup only compares with `==` against three
     strings, and the order matches `files_changed_call._paths_in`; I kept the sibling's order.

## Files changed

- `src/sds/modules/github/same_change.py` (new)
- `src/sds/modules/github/same_change_call.py` (new)
- `src/sds/modules/github/__init__.py` (two lines)
- `src/sds/modules/__init__.py` (one sentence)
- `tests/modules/github/test_same_change.py` (new)
- `tests/modules/github/test_same_change_call.py` (new)
- `docs/superpowers/reports/p2-s4-same-change-call-report.md` (this report)

## Self-review

- The comparison holds no reader and reads no network; the call module imports only `_call_json`,
  `answers`, `repository`, and `same_change`. No import cycle (`same_change` imports `reader`, which
  doesn't import either new module).
- No path, line, or count leaves either module: the reply's keys are fixed at five, and every reason is
  a constant. Tests put a distinctive path and line into the reads, into an incoming couldn't check's
  `asked` and `reason`, and into malformed replies and asks, and assert them absent from every reply and
  reason.
- `read_reply` fails closed: an exact string match of the answer (a capitalized answer, a trailing space,
  `"the answer"`, and `true` are each couldn't check), each of the four commits checked (parametrized over
  all four keys, and the two rounds swapped), and any other key couldn't check.
- No existing file's assertion changed; no file outside the handoff's list changed.

## Concerns

- **A mode change isn't in the comparison.** GitHub's patch doesn't carry a file's mode, and
  `lines_changed` doesn't read it. So two rounds with the same lines, where one also changes a file's
  mode (for example, makes a script runnable), compare the same. A mode-only change has no patch, so it's
  already couldn't check at the reader. The handoff defines the same as "equal reads", and `reader.py` is
  out of this piece's scope, so I didn't change it. HQ might weigh this before the joining piece makes
  the comparison the client's acceptance.
- How I ran things: my throwaway files (a mutation backup and check logs) went into `/tmp` itself, not
  into a new `/tmp` directory as the handoff says. I removed them before finishing. I stopped one stale
  `make check` of my own by process IDs I found with a name search and confirmed against this
  worktree's command line before stopping them; no other process was touched.
- The handoff's `## Standards` names no standard for dataclass-based call arguments. `Rounds` replaces four
  positional strings; the sibling calls take positional strings.

## Rules followed

- **Rule 5 (the flow runs one way).** Nothing here moves work; the comparison only answers whether two
  rounds' changes are the same. Its use as Release's gate is the joining piece's.
- **Rule 6 (every stage is accounted for).** Not applicable: no stage's record is written here.
- **Rule 9 (a change that breaks the app never rolled out).** Not applicable: nothing rolls out or back.
- **Rule 10 (two acceptances for work the client asked for).** The comparison is strict so a wrong "the
  same" can't skip the client: equal reads whole, context lines and hunk markers included; a `copied` file,
  an empty read, or any read that isn't the answer is couldn't check, which the joining piece turns into
  asking the client again.
- **Rule 11 (the record names who acted).** Not applicable here: nothing is recorded. The call is under
  the GitHub module's name, so the joining piece can name the module.
- **Rule 12 (an instance holds only its own client's secrets).** Not applicable: no secret is held.
- **Rule 16 (SDS checks a step done by hand).** Not applicable: no step by hand.
- **Rule 18 (no instance holds the full hosting credential).** Not applicable.
- **Rule 21 (work never waits silently; a retry is safe).** The comparison and the call are pure: the same
  reads and the same ask give the same text, so a retry does no harm.
- **Rule 23 (a secret never appears in a log or the record).** The reply holds the four commits and the
  answer only. No path, line, or count, and no reason from GitHub, reaches a reply or a reason; tests
  assert a distinctive path and line absent.
- **Rule 25 (a module acts only on what its piece of work names).** The ask names exactly four commits,
  and `read_reply` refuses a reply for any other four, or for the rounds swapped.
- **Rule 27 (Release puts live the exact candidate Verify checked).** Not changed here; the reply names the
  exact commits compared, so the joining piece can match them.
- **Rule 28 (SDS only adds to the record).** Not applicable: nothing is written.
- **Rule 30 (everything from outside is checked before use).** `asked` and `read_reply` are strict: JSON
  with no constant and no repeated key, the exact key set, each commit in its form, the exact commits
  asked about, and an answer that's one of the three by exact value; anything else is refused or couldn't
  check, with a fixed reason.
- **Rule 34 (Make can't change what Verify checks).** Not applicable: no Make or Verify code changed.
- **Rule 35 (the Warden's stop outranks everything).** Not applicable: the comparison doesn't act; the
  call is placed and answered by the conveyor, which honors the stop.
- **Rule 36 (a rolled-back change is held).** Not applicable.

## Build qualities

1. **Every fact has one home.** The four commits' check is in `Rounds`; the module's name is
   `files_changed_call.MODULE`; the JSON reading is `_call_json`; `FileChange` and `HUNK` come from
   `reader`. The only copy is the status text `"copied"` (`COPY`), which `reader.FILE_STATUSES` holds in a
   set with no named constant of its own.
2. **Couldn't check is never fine.** Three answers, each named; couldn't check has a reason, and a read
   that isn't the answer, a copy, no files, and any untrustworthy reply are each couldn't check.
3. **One part does one job.** The comparison (65 lines) and the call (109 lines) are separate files.
4. **Parts talk through a stated contract.** The ask and reply shapes are stated in the call's docstring and
   checked by `asked` and `read_reply`, with round-trip tests.
5. **Tests prove behavior, and they run.** 75 tests, written first; three mutations each fail named tests.
6. **Nothing dead stays.** I removed two run-time type checks the types check makes unreachable.
7. **A document says what the code does.** Both docstrings and the two statements describe the code as
   built.
8. **A standard that matters is checked by a machine.** No new standard; the existing checks (`words`,
   `areas`, `secrets`, lint, format, types, tests) cover this change.

## Standards followed

- **Code Brain 4 (BLOCK): never silently swallow an exception.** Both `except` blocks carry an inline
  "Not swallowed" reason and turn the exception into couldn't check (in `read_reply`) or a refusal (in
  `asked`, `_rounds`), as `files_changed_call` does. Nothing logs, since this piece adds no logging.
- **Code Brain 5 (BLOCK): never log secrets or full request bodies.** No logging; no path or patch line
  in a reply or a reason.
- **Code Brain 3 (BLOCK): structured JSON logs.** Not applicable: no logging added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`.** Ruff lint and format and Pyright pass;
  `make check` is the gate, locally and in CI; tests are behavioral, written first, with mutations shown.
