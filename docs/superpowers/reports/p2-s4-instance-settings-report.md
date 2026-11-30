Outcome: done

# Report: the instance's settings

Worker: W-360. Handoff: `p2-s4-instance-settings`. PR: [AlobarQuest/sds pull request 4](https://github.com/AlobarQuest/sds/pull/4), not merged.

- **Tests collected:** 134 before, 477 after. The 343 added tests are all in `tests/instance/`. (On `main` with pull request 2 merged, the totals are larger by that pull request's tests.)
- **`make check`:** `all checks: passed`, locally and in CI. [Run 46531173644](https://github.com/AlobarQuest/sds/actions/runs/46531173644), on `f5e8245` merged with `main`, collected 1204. The commit after it changes this report only.
- **Stop points:** none reached.

## What I built

Everything is in `src/sds/instance/`: pure Python and the standard library. It has no database, HTTP, environment read, or logging, and it declares no product setting.

| Point | Where | What it does |
|---|---|---|
| 1. Declaring | `kinds.py`, `declarations.py`, `setting_names.py` | An area makes one object for each setting: name, meaning, kind, and limit. `Declarations` is given them all, and refuses a name that's declared twice. Nothing is registered by an import |
| 2. Narrowing | `kinds.py` | Five kinds: `WholeNumber`, `WholeNumberOrNone`, `Choices`, `Switch`, `SecretName`. Every limit is a required argument. `Declarations` takes these exact kinds only |
| 3. No default | `settings.py` | A missing setting refuses. No function has a default for a value or a path |
| 4. At start | `configuration_file.py`, `settings.py` | `read_settings(path, declarations)` gives back `Settings`, or raises `SettingsRefusedError` with every problem |
| 5. No secrets | `kinds.py` | No kind holds free text. `SecretName` is one of the names its declaration lists |
| 6. Comparing | `compare_settings.py` | `compare_settings(in_use, recorded)`, through `run_check` |

The area's `__init__.py` statement is more exact. No other area's statement changed.

## The rule tests, and what each leaves

Commit `dc9d95b` holds the rule tests, before any code. Afterward I changed them in four ways: lint and type fixes; the kind for a set renamed, because "member" has one meaning in the glossary; one test renamed and widened into `test_settings.py`; and the made-up kind's overridden method, whose name had to match the code. No test is skipped, marked, or failing.

| Rule | What the tests here hold | What's left, and for which area |
|---|---|---|
| 20 | Every way that a file or a setting is bad refuses, and the bad settings are named in one answer. Good settings are all given back | That an instance calls `read_settings` before it does anything else, and stops on a refusal: the instance, when it has a start (step 6). No test for it can pass yet, so these aren't written: `test_rule_20_an_instance_reads_its_settings_before_anything_else`, `test_rule_20_an_instance_does_not_start_on_a_refusal` |
| 32 | A value inside its limit is accepted and one outside refuses, for every kind. Zero and none only where the declaration says so. A declaration that doesn't say its limit is refused. What can't be read refuses | That the code which uses a setting treats its limit as the most it allows, and that a limit in a declaration matches its house rule: each area that declares a setting. That a Warden's limit on a directive narrows it: members and directives. That no setting overrides the stop: rule 35, the instance. Not written: `test_rule_32_a_house_rules_setting_is_within_the_house_rule`, `test_rule_32_the_wardens_limit_narrows_a_directive`, `test_rule_32_no_setting_turns_off_the_stop` |

## Version 1

### Findings

| Finding | Answer |
|---|---|
| ARCH-001 (ORC-058) | Not ruled out; one cause is. What differs between instances is in one file whose path is passed in, and nothing here holds an address or an id. Creating an instance (rule 15) is step 6 |
| ARCH-013 (ORC-058) | Partly. No setting can hold a key, which version 1's settings did. Who holds the GitHub App key, and the shared host's root, are the landlord's |
| ARCH-005 (ORC-052) | Not ruled out. Nothing here knows a language or a repository's layout. The finding is in onboarding, Propose, and the modules |
| INV-009 (ORC-052) | Partly. A value can't go past the limit in the code, and there's no default or mode that widens one. An exception kept "until SDS is in operation" would be a limit in the code, so each area's declared limit is where it must not come back |

### Detail rules

| Rule | Answer |
|---|---|
| 28 (a declared claim time may only lengthen the default, up to a ceiling; an unreadable policy gives the default) | The ceiling is kept as a test: `test_rule_32_a_number_outside_its_limits_refuses`. "Only lengthen" is a number's lowest value. The fallback to a default is dropped: rule 32 says that what can't be read refuses. The claim time itself belongs to the orchestrator |
| 107 (windows are optional on most rows; some claims skip them) | Belongs to a later piece. Hours are a setting (map question 11), and which work they bind is the orchestrator's. What's kept here is the contract: "optional" becomes something a declaration says |
| 122 (rotation execution) | Belongs to later pieces: modules, identity and secrets, and Release. The part that's a settings lesson is kept as tests: a configuration file holds names and never a value, and a bad one is refused by name |
| 135 (a rotation claim asks the window at the server, and fails closed) | The window check belongs to the orchestrator. "Fails closed" is kept as rule 32's tests: a setting that can't be read refuses. The value is now a setting, as the row itself says |

Version 1's lessons that shaped this: switches on when missing (ORC-058), optional values that turned a control off (`config.py`'s note on an unbounded number, so both ends are required), a policy read on each call (ORC-052), and a loader that stopped at its first problem and repeated the parser's message (ORC-054).

## Choices I made where the model leaves it open

1. **A number says both ends.** With one end open, a very large or very small value widens. An area with no natural end has to pick one. The handoff's example reads "highest or lowest", so this is stricter.
2. **Zero is separate from the range.** `zero_allowed` says whether it's accepted. Limits that hold zero without saying so are refused.
3. **None** is the text `none` for a number (TOML has no such value) and an empty list for choices. `WholeNumberOrNone` is its own kind, so code that uses a plain number never handles none.
4. **No kind for free text, a fraction, a time of day, or one choice from several.** Text and fractions can't say how they narrow as simply, and nothing needs the others yet. A time of day can be minutes after midnight, as a whole number. An area that needs another kind adds it to `KINDS`.
5. **A switch** is true (leave what the code allows) or false (turn it off).
6. **A secret's name is one of a listed set,** in the form of a setting's name. So a secret's value put there is refused, and the store's own identifiers aren't settled here.
7. **A flat file.** A table is refused. Names are lowercase words and underscores, up to 60 characters.
8. **The file is read a statement at a time.** `tomllib` on a whole file doesn't say which name is there twice. A statement can have up to 200 lines, because each line is another parse.
9. **A line that doesn't parse** stops the reading there. The setting on that line is named if it's declared, settings before it are checked, and nothing is called missing.
10. **An undeclared name is repeated** only in a name's form. Otherwise its line is given. A secret of lowercase letters alone, put where a name goes, would be shown.
11. **A refusal does say the limit,** because the limit is in the code.
12. **`Settings` is asked by the declaration** (`value_of(LIMIT)`), so the type is known and a fallback can't be passed in.
13. **The comparison** takes the record's settings as names and values in the file's own form. A name on one side only differs. A recorded value of the wrong type couldn't be read. The limit isn't asked of a recorded value, because a release can narrow it later. An empty record differs for every setting.

## Proofs

Twenty-four mutations, each made in place and restored, with bytecode caching off. (My first run had caching on, and stale bytecode made its later lines wrong. These are from a run on `f5e8245`.) Every one is caught: 23 by failing tests, and one by a hang, a pipe that's opened. In `make check` that hang ends as couldn't check at the time limit, and not as a failed test. The five the handoff names:

| Mutation | Failing tests of 343, and the first |
|---|---|
| A missing setting gets a default | 56, `test_rule_20_a_missing_setting_refuses_and_is_named` |
| An undeclared name is ignored | 5, `test_rule_20_an_undeclared_name_refuses_and_is_named` |
| A value past its limit is accepted | 27, `test_rule_20_a_value_outside_its_limit_refuses_and_is_named` |
| Only the first bad setting is named | 3, `test_rule_20_every_bad_setting_is_in_one_answer` |
| A refusal shows the value | 7, `test_rule_20_every_bad_setting_is_in_one_answer` |

The others include a duplicate that's accepted (5), a bool as a number (2), zero assumed (4), a low end left open (8), a subclass taken as a kind (1), a second declaration accepted (3), and a recorded value that can't be read skipped (10).

Other checks:

- `/code-review` (medium): five minor findings. Three fixed: a slow parse of a long unclosed value, "is missing" said of a path that loops, and answers compared by `==`. One documented and tested: what's under a table is read and never given back. One kept: a test with `chmod(0)` needs a user who isn't root, as a test in `tests/checks/` already does.
- `code-standards risk`: normal, so `vendor-review` wasn't needed.
- Security scanner (`--category security`): no BLOCK and no WARN; one INFO finding.
- The unmerged words check (pull request 3, not changed), run on a copy with this code: 61 files and no problem.

## Files changed

`src/sds/instance/` (`__init__`, `compare_settings`, `configuration_file`, `declarations`, `kinds`, `setting_names`, `settings`), `tests/instance/` (`conftest`, `test_compare_settings`, `test_declarations`, `test_rule_20`, `test_rule_32`, `test_settings`), and this report.

## Self-review

- The longest file is `kinds.py`, at about 200 lines.
- `Settings` can't be changed by assignment, and what it holds is a tuple. Python code that sets out to bypass a frozen dataclass still can. Code can also make a `Settings` without `read_settings`.
- The refusal has no cause or context, so a traceback doesn't repeat the file. A tool that prints local variables would.

## Concerns

1. **Both ends of a number** (choice 1) bind every area that declares one. The Warden might want one-ended limits.
2. **"Zero or none".** The model doesn't say how none differs from zero. I kept both.
3. **A changed setting** takes effect at the next start only, because settings are read once. The model doesn't say when a change takes effect.
4. **The words "kind", "limit", "declaration", and "choices"** are used in their ordinary sense. None is in the glossary.
5. **The recorded form** is a contract the record's piece has to meet: a name, and the value as the file holds it.
6. **Roads `input-validation` and `feature-flags`** are unpaved, as the handoff says. No other concern lacked a standard.

This repository's `CLAUDE.md` doesn't disagree with a rule in the handoff.

## Rules followed

| Rule | Answer |
|---|---|
| 20, 32 | See the rule tests table |
| 12 | A setting names a secret and never holds one. Holding only one client's secrets is identity and secrets' |
| 14 | One file holds what differs. Nothing here is specific to a client |
| 15 | No default is written here. The set a new instance starts from is step 6's |
| 21 | Nothing waits: a pipe is refused unopened, and a statement's length is bounded. Reading again is harmless. No stage or time limit is here |
| 23 | No refusal, answer, or `repr` holds a value |
| 30 | The file and the record's settings are checked before use, type and limit |
| 35 | Left out, as the handoff says. Nothing here overrides a stop |
| 5, 6, 11, 28 | Don't apply: no work moves and nothing is recorded. The comparison changes neither side |
| 19, 26, 33 | Don't apply: no network, no access beyond one file, and no new dependency |

| Build quality | Answer |
|---|---|
| 1 | One home each: the form of a name, a limit, the list of kinds |
| 2 | The comparison uses `run_check`; what can't be read is never passed, and nothing examined isn't passed |
| 3 | Six modules, one job each |
| 4 | The declaration is the contract, and `Declarations` and `read_settings` check it |
| 5 | 343 tests, all run |
| 6 | No unused code |
| 7 | The area's statement matches |
| 8 | `make check` |

## Standards followed

| Standard | Answer |
|---|---|
| Code Brain 4 | Each caught error becomes a refusal or couldn't check, with a reason. The one `except Exception` is in the comparison: its answer is couldn't check with the error's type, and a comment says why its words aren't kept |
| Code Brain 5 | Nothing is logged, and no message holds a value |
| Code Brain 3, 6 | No logging and no `print` |
| Code Brain 7 | Each refusal names the setting |
| Code Brain 68 | `_problem` in `settings.py` is a cascade; an unknown kind is refused explicitly |
| `secrets-config`; Infra Brain 2, 591, 592, 593 | No secret, `.env` file, or token. No secret store is read |
| Infra Brain 211 | The PR is against `main` |
| code-standards `STANDARDS.md` | Followed. No `noqa` or `type: ignore` |
| Code Brain 8, 9, 10, 11, 238; Infra Brain 1, 3 to 6, 212, 1032 | Not applicable, as the handoff says |
| Roads `feature-flags`, `input-validation` | Unpaved, as the handoff says |
