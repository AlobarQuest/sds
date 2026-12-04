Outcome: done

# Report: one words-check entry covers every migration file

Worker W-430, branch `hq/p2-s4-words-migration-folder`, built on `origin/main` at `6f96365`. `origin/main` didn't move during the
work, so the merge was a no-op.

## What I built

- **A second entry shape** (choice 1), `[[assigned_name]]` in `src/sds/checks/word_exceptions.toml`, with exactly `folder`, `name`,
  and `reason`. Each value is one line of non-blank text, and `name` has to pass `str.isidentifier()`. Anything else makes the list
  couldn't check. The `AssignedName` dataclass in `src/sds/checks/word_exceptions.py` holds it. It excuses a match only inside the
  span of `name`, where a line starts with `name` and optional spaces or tabs and one `=` follow, in a file whose parent folder
  equals `folder`.
- **Nothing else is excused** (choice 2). The pattern is `^name(?=[ \t]*=(?!=))` with `re.M`, and the excused span is the name's
  own span, so the value on the same line still fails.
- **Two entries replace the four** (choice 3): one for each of the two Alembic variables, with folder
  `src/sds/record/schema/versions`. The reasons are the old entries' reasons.
- **Dead and unreadable** (choice 4). An unused `[[assigned_name]]` fails with
  `the exception for the name <name> in <folder> excuses nothing`. A folder that's missing or holds no file is dead. An entry whose
  folder holds an unread file isn't called dead. A second identical entry is never used, so it fails as dead.
- **One home for the folder** (choice 5). `test_the_migrations_folder_has_one_home` in `tests/checks/test_words_check.py` imports
  `sds.record.migrate.VERSIONS` and asserts both entries' folder is `VERSIONS` relative to the repository root. The areas check
  doesn't read imports, so it passed.
- **The list examines itself** (choice 6). `is_a_declaration` takes both shapes and covers every key's line except `reason`.
- **Docs** (choice 7). `README.md`'s exceptions bullet and `CLAUDE.md`'s words bullet describe both shapes and when to use each.

### Small choices I made

1. `read_exceptions(root)` still returns only the `[[exception]]` entries, because `named_by_the_lists` in `test_make_check.py`
   reads their `.file` and is outside the part of that file I own. A new `read_assigned_names(root)` returns the other shape. Both
   go through one private `_read`, so the file is parsed twice for each run of the words check. The cost is small, and it kept the
   helper unchanged.
2. "Optional spaces" means spaces or tabs, not `\s`, because `\s` crosses a line break (`flim\n= 1` isn't excused).
3. `name == 1` isn't an assignment, so it isn't excused (`=(?!=)`).
4. An annotated assignment (`name: str = ...`) isn't excused, as choice 1's `^name\s*=` implies. The README says so.
5. An `[[assigned_name]]` is tried before an `[[exception]]`. That's what makes the four old entries dead (choice 3), and a test
   pins it.
6. The words check examines file and directory names only against `[[exception]]` entries. An assigned name never excuses a
   name.
7. A folder value of `mig/` or `./mig` doesn't match `mig`, so it's dead, as a `file` value of `./other.py` is today.

## Tests and checks run

- New tests in `tests/checks/test_words_check.py` (made-up words only): 46 new cases across the following tests.
  - Choice 1: `test_an_assigned_name_excuses_the_name_where_it_is_assigned` (4 cases).
  - Choice 2: `test_an_assigned_name_excuses_nothing_else` (17 cases: a comment, a docstring, a value, a value on the assigned
    line, an indented assignment, `flims`, `flim_x`, `Flim`, `==`, a line break before `=`, an annotation, a second statement on
    the line, an attribute, a deeper file, another folder, the root, and a file name).
  - Choice 3's ordering: `test_an_assigned_name_comes_before_a_phrase`.
  - Choice 4: `test_an_assigned_name_that_excuses_nothing_is_failed` (5 cases),
    `test_an_assigned_name_for_an_empty_folder_is_failed`, `test_a_second_assigned_name_for_the_same_place_is_failed`, and
    `test_an_assigned_name_for_a_folder_with_a_file_that_cant_be_read_is_couldnt_check`.
  - Choice 1's refusals: `test_an_assigned_names_list_it_cant_use_is_couldnt_check` (13 cases).
  - Choice 6: `test_the_exceptions_list_is_examined_beyond_its_folders_and_names` (2 cases).
  - Choice 5: `test_the_migrations_folder_has_one_home`.
- New proof in `tests/checks/test_make_check.py`: `test_a_migrations_assigned_names_need_no_new_exception`. It runs the real
  `make check` in a cut-down copy. A new `src/sds/record/schema/versions/0099_a_proof.py` that assigns the two variables passes with
  no new entry; a comment holding the word, added to that file, fails `words` at line 5.
- Mutations, each run against `tests/checks/test_words_check.py`, with `src/` restored after (checked with `cmp` against the saved
  files):
  1. Drop the line-start anchor: 7 failures (the 4 "excuses" cases, because `down_flim` then goes to the `flim` entry and its own
     entry is dead, plus the indented, second-statement, and attribute cases).
  2. Drop "directly in the folder" (`Path(folder) in path.parents`): 3 failures (the deeper file, and the `mig/` and `./mig` dead
     cases).
  3. Skip the dead check for the new shape: 7 failures (every dead case and the duplicate).
- `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_430 make check` on the merged branch at `4d0eabf`:
  `all checks: passed`. Lint, format, and types passed (384 Python files). `tests: passed (5469 tests collected, 5469 passed)`,
  `recorded failures: 0 failed`, `areas: passed (385 files of code)`, `words: passed (393 files)`, `secrets: passed`,
  `secret files: passed`.
- CI's collected-test count: 5,422 on `main` at `6f96365` (run 47381787741). On this branch at `4d0eabf` (PR #67, run
  47395805653, success): `tests: passed (5469 tests collected, 5469 passed)`, `recorded failures: 0 failed`,
  `words: passed (393 files)`, `all checks: passed`. The difference is +46 in `test_words_check.py` (69 to 115) and +1 in
  `test_make_check.py` (72 to 73). `origin/main` was still `6f96365` after CI finished.
- `code-standards risk`: `normal`, so no vendor review.
- `/code-review` (medium): four nits, no bugs. The section "Self-review" says what I did with each.

## Pre-authorized test changes

None were used. I added no parameters to `test_an_exceptions_list_it_cant_use_is_couldnt_check`,
`test_an_exception_that_matches_nothing_is_failed`, or `test_a_second_exception_for_the_same_place_is_failed`. Their bodies build
an `[[exception]]` and assert its message, so new-shape cases went into new tests. No existing test or assertion changed.

## Files changed

- `src/sds/checks/word_exceptions.py`: the `AssignedName` shape, the two readers, and `is_a_declaration` for both shapes.
- `src/sds/checks/word_exceptions.toml`: two `[[assigned_name]]` entries replace four `[[exception]]` entries.
- `src/sds/checks/words_check.py`: assigned names are tried first, and an unused one is dead.
- `tests/checks/test_words_check.py`: the tests listed earlier, and the `assigned` helper.
- `tests/checks/test_make_check.py`: one proof, added after the exception proofs.
- `README.md`, `CLAUDE.md`: the two passages.

No migration file or anything under `src/sds/record/` changed.

## Self-review

`/code-review` found four nits:

1. An annotated assignment, which Alembic's default template writes, isn't excused. HQ's choice 1 fixes the shape as
   `^name\s*=`, and the repository's migrations don't annotate. I kept it and made the README say so. If HQ wants annotations
   excused, the pattern change is one line, and the annotation test flips.
2. The pattern isn't tied to Python syntax. A line starting `name = ...` inside a triple-quoted string, or in a non-Python file
   directly in the folder, is excused. This follows from HQ's regex. It's under concerns.
3. The test in `tests/checks/` imports from the record area. Choice 5 asks for this. It's under concerns.
4. The list is parsed twice. Small choice 1 explains why.

## Concerns

- **A line in a string is excused.** A migration that holds a multi-line string with a line starting `revision = ` has that word
  excused there. Choice 1's shape asks for a line-start match, and the check reads text, not Python. Restricting it to code would
  need a parser, which the words check doesn't use for any file. This is the one place where choice 1's shape excuses something
  choice 2 lists (a docstring, when its line starts with the assignment). I didn't treat it as a stop point, because HQ gave the
  regex and choice 2's docstring case (a docstring line that doesn't start that way) fails as tested. HQ can overrule this.
- **The checks tests import the record area.** `tests/checks/test_words_check.py` imports `sds.record.migrate` at module level, so
  a rename of `VERSIONS` stops the whole module from collecting, not only one test. The tests check gives couldn't check or failed
  in that case, so it's never reported as passed.
- **Annotated assignments.** A migration that `alembic revision` writes from the default template uses `revision: str = ...`,
  which still fails. This repository's migrations are written by hand without annotations.

## Rules followed

This is the checks foundation; its rules are those of Verify, the stage it serves (D-95). The change is to the checks code, the
first version's structure, so the behavior is proved with ordinary tests and no rule tests.

- **Rule 5** (the flow runs one way): doesn't apply. Nothing here moves work between stages.
- **Rule 6** (every stage is accounted for): doesn't apply. Nothing here writes a stage's record.
- **Rule 21** (work never waits silently): the check is a pure read of files; running it again does no harm.
- **Rule 30** (outside input is checked before use): the exceptions list is checked before use. Wrong keys, blank or multi-line
  values, a non-identifier `name`, and unknown tables give couldn't check.
- **Rule 9** (a change that breaks the app never rolled out): `make check` passes, with every earlier test unchanged.
- **Rule 10** (two acceptances): doesn't apply. This is HQ's work, and Verify's checks are the acceptance.
- **Rule 16** (SDS checks a step done by hand): an unused `[[assigned_name]]` fails, so a hand-written entry is checked, not taken
  on trust.
- **Rule 27** (Release puts live what Verify checked): doesn't apply.
- **Rule 34** (Make can't change what Verify checks): the new shape is wider than a phrase entry, since it covers every file
  directly in one folder, but it's bounded to one assignment form at the start of a line. A comment, a value, or a deeper file
  still fails, and the entries live in the checks' own list.
- **Rule 11** (the record names who acted): doesn't apply; nothing writes to the record.
- **Rule 28** (SDS only adds to the record): doesn't apply.
- **Rule 23** (a secret never appears on a command line, in a log, or in the record): no secret is read or written. The test database
  address holds no password.
- **Rule 35** (the Warden's stop outranks everything): doesn't apply.

### Build qualities

1. **One home.** The migrations folder's one home is `migrate.VERSIONS`; a test ties the TOML's folder to it.
2. **Couldn't check isn't fine.** An unusable list raises `CouldntCheckError`. An entry whose folder holds an unread file isn't
   called dead, and the unread file gives couldn't check.
3. **One part, one job.** `AssignedName` says where it excuses; `_Search` keeps the count of what's used.
4. **A stated contract, checked.** The TOML shape is stated in the README and enforced by `_entry`.
5. **Tests prove behavior and run.** 46 new cases, one `make check` proof, and three mutations that each fail tests.
6. **Nothing dead stays.** The four old entries are removed, and a dead new entry fails.
7. **Docs say what the code does.** The README and `CLAUDE.md` describe both shapes as built.
8. **A standard that matters is checked.** The words check enforces the word list; this keeps it enforced in migrations.

## Standards followed

- **Code Brain 4** (never swallow an exception silently): `_read` catches only `ValueError` and `TypeError` and re-raises them as
  `CouldntCheckError`, with the cause chained. No new `except` swallows anything.
- **Code Brain 5** (never log secrets): no logging was added.
- **Code Brain 3** (structured JSON logs in production): nothing runs in production; no logging was added.
- **Infra Brain 211** (default branch `main`): the PR targets `main`.
- **Infra Brain 2, 591, 592, 593** (no secret, `.env` file, or BWS token in a tracked file or history): none added; the secrets and
  secret-files checks passed.
- **`STANDARDS.md`** (no new suppression comments): none added.
- The test database `sds_test_hq_w_430` was created for this work and dropped at the end.
