Outcome: done

# Report: the check for words that aren't used

Worker: W-359. Handoff: `p2-s4-words-check`. PR: [AlobarQuest/sds pull request 3](https://github.com/AlobarQuest/sds/pull/3), not merged.

- **The list** is generated from the model at sds-hq `9c5ba9305331d99288f2e0d48db824c97627a045`, SHA-256 `9710cd2d7e35c3e93a879be45f31a46d4ebb8cf316b3bde27e01fac111be2a40`. It holds 23 words and phrases from 15 rows.
- **The exceptions list is empty.** Everything here could be reworded.
- **Collected tests:** 134 before, 351 after, so 217 are added. `main` gained the orchestrator's contract while this ran, so the merged branch collects 1,078.
- **CI:** [run 46529753429](https://github.com/AlobarQuest/sds/actions/runs/46529753429), on `c37fc78` (the merge of `main`), is green. The later commit changes only this report. An earlier run, [46528094944](https://github.com/AlobarQuest/sds/actions/runs/46528094944), shows the 1,078 tests and `all checks: passed` in its log.

## What I built

| File | What it does |
|---|---|
| `src/sds/checks/tree.py` | The walk that the areas check had, and reading one file's text. Both checks use the walk |
| `src/sds/checks/word_list.py` | The list's format, and reading it. A list that isn't byte for byte what the format gives is couldn't check |
| `src/sds/checks/word_list_generator.py` | The command: `.venv/bin/python -m sds.checks.word_list_generator <model>` |
| `src/sds/checks/word_list.json` | The generated copy |
| `src/sds/checks/word_matches.py` | Finds listed words in text |
| `src/sds/checks/word_exceptions.py`, `word_exceptions.toml` | The one list of exceptions |
| `src/sds/checks/words_check.py` | The `words` check |

- **The generator** takes the commit from git: the last one that changed the model. It refuses a model that differs from that commit, a table it can't parse, a table in pieces, and one with no rows.
- **The copy** also holds a SHA-256 of its own rows, so that a row removed by hand is found without the model. Someone who recomputes that digest isn't found. Only generating again finds that.
- **The check** reads every file as text, whatever its kind, and every file and directory name. No kind of file is left out. A link is examined as the path it holds. Text that isn't UTF-8, or holds a NUL, gives couldn't check.
- **Left out by name:** the list, `uv.lock`, and `docs/superpowers/reports/`. The shared walk also passes over tool output at the root (`NOT_OURS`), `.DS_Store`, and `.pyc` files in `__pycache__`.
- **An exception** has to be one line, hold more than the listed word, and match exactly, not inside a longer word. Each place is credited to one entry, so a second entry for it is dead and fails. The exceptions list is examined too: only an entry's own `file` and `phrase` values are excused in it.
- **Reworded,** with no change in behavior: `Found.unit` is `Found.things`, `PACKAGE` is `SOURCE`, `check_package` is `check_import`, and some test names and a README sentence.

## How each row is matched

Each word or phrase is matched whole, in any case, with the plural of its last word, and as part of an identifier. A phrase is matched through spaces, underscores, hyphens, capitals, one line break, and markup, and with nothing between its words. Articles (`a`, `an`, `the`) inside a phrase don't matter.

| Row | What the check can't hold fully |
|---|---|
| cell, offering, operator | Nothing beyond the general limits. Every sense fails, so Python's `operator` module needs an exception |
| connecting a member | Other forms ("connect a member", "connected member") and a word between ("connecting each member") |
| standing answer, standing rule | A word between, and the words in another order |
| package, intent package, lineage | Every sense of "package" fails, so the second term adds only a clearer name |
| revision | Every sense fails, `uv`'s included. "revise" isn't matched |
| unit, work unit | Every sense fails, a unit test included |
| dispatch | "dispatched", "dispatching", "dispatcher" |
| lease | "leased", "leasing". The replacement's "(its expiry)" is advice text; the check doesn't judge it |
| credential registry, keeper | "registry" alone passes |
| actor role, human-operator | "actor" alone and "role" alone pass |
| carry, work carrier, package intake | "carried", "carrying", and "carrier" alone |
| status ledger | "ledger" alone passes |
| retire (a record) | The sense can't be read from text, so "retire" fails in every sense. "retired", "retiring", and "retirement" aren't matched |

General limits:

- What can join a phrase: spaces, underscores, hyphens, quotes, backquotes, backslashes, the marks `*`, `#`, `>`, `/`, and `+`, a full stop with no space after it, one line break, and an article. Anything else ends the phrase (a comma, a colon, an equals sign, a bracket, a number, a blank line), so it isn't matched. Two names with such a mark between them are matched, such as a product of two names.
- A listed word run together with another in one case ("unitcount") isn't matched. Matching it makes "release" fail. A letter of a format code joined to a word (`%sunit`) is the same.
- A word that code builds at run time, or that's written in escapes, isn't matched.
- Commit messages, branch names, and pull requests aren't files, so they aren't examined.

## Tests and checks

- `make check`, locally and in CI: every answer passed; `words: passed (49 files)` before the merge, and 78 files after it.
- 16 proofs were added to `test_make_check.py`, which went from 28 to 44. They drive the real `make check` in copies: a listed word in an identifier, a comment, a docstring, a string, a file name, a directory name, a document, and an unknown kind of file; a word that only holds a listed one; a live exception; a dead exception; a missing list, an empty file, and a list with no words; a file that can't be opened; and one that isn't text. The proof of the clean tree includes `words`.
- With no list, or an empty one, `words` is couldn't check, and the combined answer is failed. A test that reads the list fails there too. The proofs assert both.
- I made 15 mutations of the check and restored each one. Each made a test fail. These are six of them:

| Mutation | Test that failed |
|---|---|
| Dead exceptions aren't reported | `test_a_dead_exception_is_failed` (through the real `make check`) |
| An unreadable file is ignored | `test_a_file_that_isnt_text_is_couldnt_check` |
| Plurals aren't matched | `test_a_word_is_found[flims]` |
| An exception's file isn't compared | `test_an_exception_excuses_nothing_else` |
| Names aren't examined | `test_a_word_in_a_name_is_failed_once` |
| The model isn't compared with its commit | `test_a_model_that_differs_from_its_commit_is_refused` |

- `/code-review`, twice. The first run's six findings: I fixed a phrase matched across a sentence's punctuation, a slow scan (12 s for a 2 MB file; a comparable 2.1 MB text takes 1.7 s), and an uncaught error for a model that isn't text. `README.md` states the others that are by design: every sense, verb forms, and how an exception's values are written. The generator still has to run from the root. The second run, on the rewritten matcher, confirmed one bug: an exception phrase with overlapping listed phrases was called bare. It's fixed, with a test that failed first. Nothing has reviewed that last fix. Its other six findings I kept: operators between two names, verb forms, the walk of untracked files, the strict form of an entry, the generator's plain write, and concern 11.
- `code-standards risk`: normal, so I didn't run `vendor-review`.
- Security scanner: 0 BLOCK, 0 WARN, 1 INFO. `uv lock --check` passes.

## Files changed

- **Added in `src/sds/checks/`:** `tree.py`, `word_list.py`, `word_list_generator.py`, `word_list.json`, `word_matches.py`, `word_exceptions.py`, `word_exceptions.toml`, `words_check.py`
- **Changed in `src/sds/checks/`:** `area_check.py`, `own_checks.py`, `pytest_check.py`, `run_check.py`, `static_checks.py`
- **Added in `tests/checks/`:** `test_word_list.py`, `test_word_matches.py`, `test_words_check.py`
- **Changed in `tests/checks/`:** `test_area_check.py`, `test_gitignore.py`, `test_make_check.py`
- **Changed documents:** `README.md`, `CLAUDE.md`, and this report, which is added

## Self-review

The longest new module is 105 lines, and each has one job. The tests were written and run before the code; they first failed on missing modules. So I used mutations to show that individual tests can fail. No rule's test is written. No dependency is added. `src/sds/orchestrator/` and `tests/orchestrator/` aren't touched.

## Concerns

1. **Verb forms.** "Retired" and "dispatched" are common in version 1. The handoff says whole words and the plural, so they pass. HQ can widen that by adding forms to the model's table.
2. **The orchestrator's contract** (PR 2) merged to `main` while this ran. I merged `main`, because a rebase needs a force push. No listed word is in `src/sds/orchestrator/` or `tests/orchestrator/`, and its `Found(...)` calls are positional, so the rename to `Found.things` doesn't break them.
3. **A bare name.** A tool that requires a file or directory named exactly a listed word, or a key with nothing around it, can't have an exception. That refusal keeps an entry from covering a whole file.
4. **A one-line file** can be covered by an entry whose phrase is its whole line. A reviewer has to see that.
5. **`dist` and the other root tool directories** are passed over because the areas check's walk does so. A file forced into git there isn't examined by either check. That predates this change.
6. **The copy goes stale** when the model's table changes. Nothing in this repository can see that, because CI can't read the model.
7. **Standards coverage.** The section covered everything this task touched.
8. **The guard hook** refused one command of mine: the generator test's throwaway commits skipped git hooks. I removed the flag and didn't work around the guard.
9. **Pull request text and commit messages** name the old identifiers, which hold listed words. They aren't examined.
10. **Files that aren't text.** An image, a font, or a compressed fixture gives `words` couldn't check, and no exception can cover it. That follows the handoff ("a file it can't read gives couldn't check"). HQ has to decide what happens if version 1's code brings one.
11. **Proofs tied to the model's wording.** `test_make_check.py` finds its words by their replacement text ("launch" and "claim (its expiry)"). If a regenerated list changes "launch", that file can't be collected and the tests check says so.
12. **Local files.** The check walks the tree, not git's list, so an untracked file that isn't text gives couldn't check on that machine.

This repository's `CLAUDE.md` doesn't disagree with any rule.

## Rules followed

| Rule | Answer |
|---|---|
| 5, 6, 9, 10, 11, 16, 27, 28, 35 | Don't apply: this is a check of this repository's own tree, and no work travels through it. It adds nothing to the record |
| 21 | No work waits here. The check and the command can run again without harm. The generator's git calls have a time limit |
| 23 | No secret is used. A finding names the file, line, and listed word, not the line's text, so an untracked secret file's contents don't reach the output |
| 30 | The model's file, the generated copy, and the exceptions list are each checked before use, and refused if their shape is wrong |
| 34 | Doesn't apply yet: this isn't a check that Verify runs on a member. Nothing in the tree being checked can excuse itself except an entry in the one list |

Build qualities:

| Quality | Answer |
|---|---|
| 1 | The model is the home. The generated copy names its source. The walk has one home, `tree.py` |
| 2 | An unreadable file, list, or exceptions list, or nothing examined, is couldn't check |
| 3 | One module for each job |
| 4 | The list's format is stated in one place, and reading it checks it |
| 5 | Covered under "Tests and checks" |
| 6 | A dead exception fails |
| 7 | `README.md` and `CLAUDE.md` describe the check |
| 8 | This is that check, for the words |

## Standards followed

| Standard | Answer |
|---|---|
| Code Brain 4 | No error is swallowed. Each becomes couldn't check with its reason, or stops the generator |
| Code Brain 5 | Nothing is logged, and no file content is printed beyond a listed word or an exception's phrase |
| Code Brain 3, 10 | No logging is added |
| Code Brain 6 | No `print()` is added. The generator's refusal goes to standard error through `sys.exit` |
| Code Brain 7 | Each reason names the file and the cause |
| Code Brain 68 | Each predicate answers one question; whether a match is excused is a cascade that ends in "no" |
| Infra Brain 211 | The pull request is against `main` |
| Infra Brain 2, 591, 592, 593 | No secret, `.env` file, or token is added; the scanner agrees |
| `ci-gate`, `linting-formatting`, `testing-strategy` | Ruff, Pyright, and pytest pass in CI. No suppression comment is added. Tests drive behavior |
| Not applicable | Code Brain 8, 9, 11, 238; Infra Brain 1, 3 to 6, 212, 1032, as the handoff says |
