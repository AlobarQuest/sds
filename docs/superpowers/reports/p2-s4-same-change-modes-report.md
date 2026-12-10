Outcome: done

# Report: the same-change comparison reads each round's file modes (D-139)

Worker W-491. Branch `hq/same-change-modes`, PR #129 (open, not merged). Built on `4835d31`, then
merged with `origin/main` at `8b9f5a7` (#128) before the final push (merge `08958de`).

## What I built

- **The modes read.** `GitHubReader.file_modes(commit, paths)` in `src/sds/modules/github/reader.py`
  gives `GitHubAnswer[tuple[FileMode, ...]]`: one `FileMode(path, mode)` for each asked path, sorted
  by path, with `mode` set to None when the commit's tree doesn't hold the path. It makes two GETs
  through `_get` and the permit:
  1. `commits/<commit>`. The reply's `sha` must be the asked commit. The tree sha is
     `commit.tree.sha`, checked with the commit shape (`replies.commit`).
  2. `git/trees/<tree sha>` with `recursive=1`. The reply's `sha` must be that tree sha, and
     `truncated` must be `false`, read with `replies.flag`.

  Each entry needs `path` and `type` text (`replies.text`) and a mode in `TREE_MODES` (`replies.one_of`).
  A path listed twice anywhere in the tree is couldn't check. `TREE_MODES` holds git's five modes
  for a tree entry, and its comment cites GitHub's REST reference for creating a tree. The read is
  never not there; a 404 is couldn't check. `asked` names the commit only. A wrong-shaped commit is
  refused with `ValueError` before anything is sent, and so are paths that aren't a collection of
  non-empty text. The refusal doesn't repeat a path. The module docstring has one new paragraph.
- **The comparison.** `same_change.compare(accepted: Round, rebuilt: Round)`. `Round` is a frozen
  dataclass holding `lines` (the `lines_changed` read) and `modes` (the `file_modes` read). The
  answer is the same only when the line reads are equal whole, as before, and the modes are
  identical. The modes are compared at each round's own candidate commit, for every path in the
  union of both rounds' changed paths (a rename's new path). Checks run in this order, and each
  couldn't check outranks different:
  1. `NOT_READ`: a line read isn't the answer.
  2. `MODES_NOT_READ`: a modes read isn't the answer.
  3. `COPIED`: a round copies a file.
  4. `NO_FILES`: a round changes no file.
  5. `UNCOVERED`: a modes read wasn't asked for a file either round changed. This is kept apart
     from "not in the tree".
  6. `TREE_DISAGREES`: a round's tree disagrees with its changes. Either a file the round didn't
     remove isn't in its tree, or a file the round removed is still in its tree.

  After those checks, the answer is the same or different. The failure path raises `CouldntCheck`
  inside and turns it into couldn't check, with an inline reason comment.
- **The call.** `same_change_call.py` changed only in its module docstring. It says the module also
  reads each round's modes at its candidate commit, and that a reply holds no mode.
  `src/sds/modules/github/__init__.py` changed one line.
- **Tests.** `tests/modules/github/test_file_modes.py` is new and holds 35 tests. The other test
  changes are as follows:
  - `test_same_change.py`: every existing call goes through a local `same_change(...)` wrapper that
    adds equal modes reads. No assertion changed. There are 14 new test functions, which collect
    17 tests.
  - `test_same_change_call.py`: the answering helper reads modes for the union of both rounds'
    paths. There are two new cases, one where only a mode differs and one where a round's tree is
    truncated.
  - `conftest.py`: new `Made` helpers `commit_with_tree`, `entry`, `tree`, and `on_modes`.
    `on_commit` is unchanged.
  - `test_rule_23.py` and `test_rule_25.py`: the new read is added to their lists of reads, and
    `READS` holds `file_modes`.

## Tests and checks run

- Red first: before the code, `uv run pytest tests/modules/github` failed with
  `ImportError: cannot import name 'TREE_MODES'`.
- `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_491 make check` on `2756f74`, before
  the review fixes, ended `all checks: passed`. The lint, format, types, tests, areas,
  words, secrets, secret files, and pins checks all passed, and `recorded failures` reported
  0 failed. Tests: 9,482 collected and 9,482 passed (9,430 at `4835d31`).
- After the review fixes (two more refused-paths cases) and the merge of `origin/main` at `8b9f5a7`,
  the same command on `08958de` ended `all checks: passed`, with 9,521 collected and 9,521 passed,
  and `recorded failures: 0 failed`. This piece adds 54 tests (9,484 on `4835d31`), and #128 brought
  the other 37.
- CI: see the following section.
- Mutations: each was applied alone, run against `tests/modules/github`, and then restored. `cmp`
  confirmed the restore against a saved copy.
  1. Ignore `truncated` (`if False:`). Three tests failed:
     `test_file_modes.py::test_a_tree_that_cant_be_trusted_is_couldnt_check` for a truncated tree,
     no truncated flag, and a truncated flag that isn't true or false.
  2. Compare modes only for the rebuilt round's files. This failed
     `test_same_change.py::test_a_file_a_round_changed_missing_from_its_tree_is_couldnt_check_even_when_lines_differ`.
  3. Let a failed modes read fall through to different. Seven tests failed, including
     `test_a_modes_read_that_isnt_the_answer_is_couldnt_check_even_when_the_lines_differ` (both
     ids) and
     `test_same_change_call.py::test_the_module_answers_couldnt_check_when_a_rounds_modes_arent_read`.
- `code-standards risk --repo .` gave `normal`, so `vendor-review` wasn't needed.
- `/code-review` at medium on `main...HEAD` returned three findings, handled as follows:
  - Important: a file only one round added makes the other round's tree "disagree", so the answer
    is couldn't check instead of different. **Kept as built.** HQ's choice 2 says "A file a round
    didn't remove but whose path isn't in that round's tree is couldn't check", without limiting it
    to files that round changed. Both answers ask the client again. See Concerns.
  - Nit: a rename's old path isn't checked as absent from the tree. **Not changed.** When the two
    line reads are equal, both rounds list the same rename. GitHub reports a rename whose source
    remains as copied, which is already couldn't check.
  - Nit: no `src` caller builds `Round`. **No change needed.** No `src` code calls `compare`, and
    the answering side lives in the tests by design (choice 3). The join is a later piece.

## CI

PR #129's `make check` job on `2756f74` (run 48436323442) passed. It ended `all checks: passed`, with tests at
9,482 collected and 9,482 passed, and `recorded failures: 0 failed`. The tests check took about
6 minutes 23 seconds in CI: the types check reported at 00:05:02 UTC and the tests check at
00:11:25 UTC on 2026-12-10. The whole `make check` step took 6 minutes 41 seconds.
The run on the final head is in the following paragraph.

On the final code head, `08958de` (run 48439394395), `make check` passed: `all checks: passed`, with
tests at 9,521 collected and 9,521 passed, and `recorded failures: 0 failed`. The tests check took
about 9 minutes 53 seconds: types reported at 00:24:54 UTC and tests at 00:34:47 UTC. The whole step
took 10 minutes 19 seconds. The commit after `08958de` changes only this report.

## Files changed

- `src/sds/modules/github/reader.py`: the `file_modes` read, `FileMode`, `TREE_MODES`,
  `_tree_of`, `_paths_asked`, `_modes`, and one docstring paragraph.
- `src/sds/modules/github/same_change.py`: `Round`, the modes comparison, three new reasons, and the
  docstring.
- `src/sds/modules/github/same_change_call.py`: the docstring only.
- `src/sds/modules/github/__init__.py`: one line.
- `src/sds/modules/__init__.py`: the module contract's GitHub-read sentence and comparison sentence.
- `tests/modules/github/test_file_modes.py`: new.
- `tests/modules/github/test_same_change.py`, `tests/modules/github/test_same_change_call.py`,
  `tests/modules/github/conftest.py`, `tests/modules/github/test_rule_23.py`, and
  `tests/modules/github/test_rule_25.py`.

## Small choices the model left open

- The read is named `file_modes`, and its value is a tuple of `FileMode` sorted by path, so the
  value can't change once read. "No mode" is a None inside an entry, because `GitHubAnswer` refuses
  a None value.
- An empty `paths` is allowed and gives `()` after both GETs. The answering helper can then ask
  even when a line read failed. `compare` already answers couldn't check in that case.
- A removed file that its round's tree still holds is couldn't check (`TREE_DISAGREES`). The handoff
  doesn't name this case. Build quality 2 favors couldn't check.
- The duplicate-path check covers the whole tree, not only the asked paths.
- Each entry's `type` is checked as text and not matched to its mode, because the handoff asks only
  for text.
- The order of checks within a round is `UNCOVERED`, then `TREE_DISAGREES`, accepted round first.

## Self-review

- Reasons are fixed strings. The tests check for a distinctive path and mode in every couldn't-check
  reason from the read and from the comparison, and the call's reply holds neither (checked with
  `100755`).
- The token path is unchanged: `_get` with the Authorization header, and `_answer` scrubs the
  reason. Rule 23's token tests cover the new read.
- No new logging, no dependency, and no file outside the handoff's list. `recorded_failures.toml`
  stays empty.

## Concerns

- **The tree rule for a path the other round alone changed.** I built choice 2 as written: for every
  path either round changed, each round's tree must hold it unless that round removed it. So a
  rebuild that adds or drops a file reads couldn't check, not different. Both outcomes ask the
  client again, but couldn't check may first spend Verify's tries (D-136, "after its tries"). The
  reviewer suggested applying the tree check only to the paths a round itself changed, which would
  give different. If HQ prefers that, it's a two-line change in `_modes_of` plus the flipped test
  `test_a_file_only_the_other_round_changed_missing_from_a_tree_is_couldnt_check`.
- **`src/sds/modules/__init__.py`.** Its module contract lists the GitHub reads in one sentence and
  the comparison in the next. The handoff allows adding the read to the first sentence. I also
  updated the second, so the contract doesn't misstate the comparison (build quality 7). That's two
  sentences, not one; revert the second if HQ wants it kept to one.
- This piece touches no concern that the Standards section leaves out.

## Rules followed

- **5** (the flow runs one way): the comparison and read only answer, and the later join gates
  Release on them; nothing here goes back to Decide.
- **6** (every stage is accounted for): not affected; no stage record is written here.
- **21** (work never waits silently; a retry is safe): both GETs are reads with the reader's time
  limit, so repeating them does no harm.
- **25** (a module acts only on what its work names): the read sends only GETs, under the
  repository's permit, for the commit it's given. It returns only the asked paths.
  `test_rule_25.py` lists `file_modes` and checks its requests.
- **30** (outside data is checked before use): both replies' shas, the `truncated` flag, each
  entry's shape and mode, and duplicate paths are checked, and anything else is couldn't check.
- **9, 10** (no accepting a break; two acceptances): a wrong same would skip the client's
  acceptance, so any doubt answers couldn't check or different, never the same.
- **16, 27, 34, 36**: not touched; no hand step, Release fingerprint, Make command, or hold here.
- **11, 28** (the record names who acted; only adds): nothing is written to the record here. The
  entry's writer is a later piece.
- **12, 18** (an instance's own secrets; no full hosting credential): the reader holds only its
  repository's token, as before.
- **23** (a secret goes from the store to its user): the token goes only into the Authorization
  header. `test_rule_23.py` runs the new read through its header and echoed-token tests.
- **35** (the Warden's stop): not affected; nothing here acts.

## Build qualities

1. One home for each fact: `TREE_MODES` holds the modes, the reasons are constants in
   `same_change.py`, and the checks reuse `replies`.
2. Couldn't check is never fine. Every failure of the read and every doubt in the comparison
   answers couldn't check, ahead of different. Mutation 3 proves the precedence.
3. One job per part: the read reads, and `compare` compares; `_modes_of` is a small helper.
4. A stated contract that something checks: `Round` and `FileMode` are typed, and the call's shape
   is unchanged and still tested.
5. The tests prove behavior and they run: 54 new tests, and three mutations each caught.
6. Nothing dead stays.
7. The docstrings of `reader.py`, `same_change.py`, `same_change_call.py`, and `__init__.py` say
   what the code does.
8. The checks run in `make check` and CI.

## Standards followed

- **Code Brain 4 (BLOCK), no silent swallow:** both new failure paths have an inline
  "Not swallowed" reason and come out as couldn't check with that reason. Nothing is logged,
  because the reader's other reads don't log either.
- **Code Brain 5 (BLOCK), no secrets in logs:** there's no logging, and no reason holds a path, a
  mode, reply text, or the token.
- **Code Brain 3 (BLOCK), structured logs:** doesn't apply; nothing is logged.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and the type check
  passed in `make check`. The tests came first, with a red run, and the mutation runs are recorded
  in the preceding section.
