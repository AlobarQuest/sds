Outcome: done

# Report: a setting kind for a Bitwarden ID, and the Bitwarden adapter's settings

Worker W-466. Handoff `p2-s4-bitwarden-settings`. Branch `hq/p2-s4-bitwarden-settings`, base
`2f4c447`. `origin/main` hadn't moved past the base when I merged it, so the merge was a no-op.

## What I built

- **`BitwardenId`** in `src/sds/instance/kinds.py`: one UUID in lowercase hex. `typed` refuses a
  value that isn't text (`WrongTypeError`, "it isn't a Bitwarden ID as text"). `allows` is
  `UUID_HEX.fullmatch`. `limit` is "a UUID in lowercase hex". It's in `KINDS`, and the module
  docstring lists it among the kinds that hold text of a form the code fixes. The docstring also says
  why it can't hold a secret's shape: every shape in `sds.checks.secret_shapes` needs a character
  that a lowercase-hex UUID doesn't hold.
- **`src/sds/modules/bitwarden/settings.py`** declares five settings, with no caller, exported as
  `BITWARDEN_SETTINGS`:

  | Setting | Kind |
  |---|---|
  | `bitwarden_organization` | `BitwardenId` |
  | `bitwarden_sds_project` | `BitwardenId` |
  | `bitwarden_client_project` | `BitwardenId` |
  | `bitwarden_api_server` | `HttpsAddress` |
  | `bitwarden_identity_server` | `HttpsAddress` |

- **`check_the_projects_differ(settings)`** compares the two project settings exactly. When
  they're equal, it raises `SettingsRefusedError` with one problem:
  `"bitwarden_client_project: it's the same as bitwarden_sds_project"`. If either setting is
  missing, `value_of` raises `LookupError`, which names that setting.
- The docstrings of `settings.py` and the package's `__init__.py` say the following:
  - The settings exist.
  - The instance's start runs the check.
  - Building the store, the writer, and the temporary secrets' part from these settings belongs to
    the wiring piece.

  Nothing builds a part from these settings, and `account.py`'s behavior is unchanged.

## Scope: HQ's amendment (2026-12-06 ~14:40 UTC)

Choice 1 imported `UUID_HEX` from `sds.modules.uuids` into `kinds.py`. Change Manager loads
`kinds.py`, so that import made Change Manager load `sds.modules`.
`tests/change_manager/test_light_settings_and_application.py` refuses that. I stopped and asked.
HQ chose option 1, which widens the file list as follows:

- New `src/sds/identity_and_secrets/uuids.py` holds `UUID_HEX`, unchanged. Its docstring names
  its readers and says it imports nothing from SDS.
- I deleted `src/sds/modules/uuids.py`. There's no re-export or alias.
- I changed only the import line in each of `src/sds/instance/kinds.py`,
  `src/sds/modules/bitwarden/account.py` (the one exception to "account.py unchanged"), and
  `src/sds/modules/alert_hub/replies.py`.
- I moved `tests/modules/test_uuids.py` to `tests/identity_and_secrets/test_uuids.py` with
  `git mv`, and changed only its import line.
- `test_light_settings_and_application.py` is untouched and passes as written.

## Tests and checks

I wrote the tests before the code and saw them fail first. The kind's tests failed on the missing
name, and the settings tests failed on `ModuleNotFoundError`.

- `tests/instance/test_rule_32.py` (new cases only):
  - Accepted: three lowercase UUIDs.
  - Refused, each with the exact limit problem and without the value: uppercase, braces, a missing
    group, no hyphens, a trailing or leading space, a trailing newline, the shape inside a longer
    text (at either end, and after `urn:uuid:`), a non-hex letter, and empty text.
  - The limit's words.
  - `WrongTypeError` for `None`, a number, `True`, a list, a table, and bytes.
- `tests/instance/test_rule_20.py` (new cases only): a good ID is given back; a wrong type refuses
  and names the setting; a bad ID refuses and names the setting, without the value.
- `tests/modules/bitwarden/settings/` (new directory, with its own `conftest.py`, so no existing
  fixture changed):
  - `Declarations` takes the five settings each once. It also takes them together with
    `EVERY_LOGIN_SETTING` and `CHANGE_MANAGER_SETTINGS` with no name clash (those two share three
    settings, which are declared once).
  - Good values read.
  - Equal projects refuse, naming both settings.
  - An uppercase project from a file refuses only as a bad ID.
  - Projects that differ only by case pass the check when built directly, so the comparison is
    exact.
  - A missing project setting raises `LookupError` naming it.
  - Rule 23: no refusal, from the check or from a bad ID in any of the three ID settings, repeats
    the value. The values are UUIDs made at run time.
- `make check` (final run, after committing this report): see the next section.
- `code-standards risk`: `high-risk`. It matched the `secrets` rule on
  `src/sds/identity_and_secrets/uuids.py` and `tests/identity_and_secrets/test_uuids.py`, by their
  path. Before the amendment, the verdict was `normal`.
- `vendor-review` (review directory `/tmp/vr-w466-Bifk`): **approved**. "Review complete: 2 of 2
  seats succeeded; agy off by configuration."
  - claude: ok, approve, 0 findings.
  - codex: ok, approve, 0 findings.
  - agy: off by configuration.
  - Findings: 0. Dropped: 0.
- `/code-review` (medium, before the amendment): three nits, none changed.
  - `kinds.py` imports from `sds.modules`. The amendment resolved this.
  - The check has no caller. That's by choice 4.
  - Only the project pair is compared. That's by choice 3; the organization is a different kind of
    ID.

### Final make check

- Collected tests: **8,645**. That's the base's 8,595 plus the 50 new tests: 22 in `test_rule_32.py`,
  9 in `test_rule_20.py`, 9 in `test_bitwarden_settings.py`, and 10 in the new `test_rule_23.py`.
  The move of `test_uuids.py` changes no count.
- `make check`, run after this report was committed: `all checks: passed`.

## Files changed

- `src/sds/instance/kinds.py`
- `src/sds/modules/bitwarden/settings.py` (new)
- `src/sds/modules/bitwarden/__init__.py` (docstring only)
- `src/sds/identity_and_secrets/uuids.py` (new; amendment)
- `src/sds/modules/uuids.py` (deleted; amendment)
- `src/sds/modules/bitwarden/account.py` (import line; amendment)
- `src/sds/modules/alert_hub/replies.py` (import line; amendment)
- `tests/modules/test_uuids.py` moved to `tests/identity_and_secrets/test_uuids.py` (import line;
  amendment)
- `tests/instance/test_rule_32.py` and `tests/instance/test_rule_20.py` (new cases only)
- `tests/modules/bitwarden/settings/conftest.py`, `test_bitwarden_settings.py`, and
  `test_rule_23.py` (new)
- This report

## Self-review

- Each choice is built as written. The names are mine: `BitwardenId`, the five setting names,
  `BITWARDEN_SETTINGS`, and `check_the_projects_differ`.
- There's no existing assertion change and no recorded failure. I didn't touch
  `login_settings.py`, the migrations, `pyproject.toml`, `uv.lock`, `README.md`, `CLAUDE.md`, the
  workflow, the `Makefile`, `word_exceptions.toml`, `recorded_failures.toml`, or `PROJECT.md`.
- No dependency is added and no import cycle was introduced. I imported `sds.instance.kinds` and
  `sds.modules.bitwarden.settings` each in a fresh `python -I`.
- I named the new test directory `tests/modules/bitwarden/settings/`, after the module it tests.
- I used test database `sds_test_hq_w_466`, which I created for this run.

## Concerns

- **Rule 20 isn't held at a start yet.** No start path calls `check_the_projects_differ` or reads
  `BITWARDEN_SETTINGS`. The start path and its rule 20 start test belong to the wiring piece. Until
  then, the docstrings' "the instance's start runs it" describes the planned caller, the same way
  `login_settings.py` does.
- **A stale docstring in a moved test.** `tests/identity_and_secrets/test_uuids.py` still says "the
  shape of a UUID that the modules check". The amendment allowed only its import line to change,
  so I left the docstring as it was. This is a one-line fix for a later piece (build quality 7).
- **The risk verdict depends on the path.** Moving the file under `identity_and_secrets/` made the
  diff `high-risk` by path alone. The content is one unchanged regular expression.
- The handoff's premise that `instance/` already imports from `sds.modules` was true of other files,
  but not of `kinds.py`. HQ's amendment records that.

## Rules followed

- **5** (the flow runs one way): doesn't apply. No flow or stage code changes.
- **6** (every stage is accounted for): doesn't apply. There's no stage record.
- **9** (a change that breaks the app never rolled out): every existing test passes unchanged,
  including Change Manager's light-load test, which first exposed the break.
- **10** (two acceptances): doesn't apply. There's no acceptance path.
- **11** (the record names who acted): doesn't apply. Nothing writes to the record.
- **12** (an instance holds only its own client's secrets): each setting names one client's two
  projects in the Warden's organization. The settings hold IDs, never a secret.
- **14** (instances differ only in settings and secrets): the organization, both projects, and
  both server addresses are settings, not code.
- **15** (one repeatable process creates an instance): doesn't apply. There's no creation step.
- **16** (SDS checks a step done by hand): doesn't apply.
- **18** (no instance holds the full hosting credential): doesn't apply.
- **19** (a member's app can't reach its instance): doesn't apply.
- **20** (an instance checks its settings when it starts): the kinds refuse a bad ID or address
  when the settings are read, naming the setting. The rule 20 tests prove that, and
  `check_the_projects_differ` refuses equal projects by name. The start path that runs them belongs
  to the wiring piece, so I don't claim that rule 20 is held at a start.
- **21** (work never waits silently): doesn't apply. There's no waiting step.
- **23** (a secret goes from the store to the thing that uses it): no refusal repeats a value. The
  rule 23 tests prove it with run-time values. The access token isn't a setting.
- **25** (a module acts only on what its piece of work names): doesn't apply. Nothing acts.
- **26** (each part has only the access it needs): the two projects are separate settings and must
  differ, which keeps the token's write project apart from its read-only one. Per-part scoping is
  left out, as the handoff says.
- **27** (Release puts live the exact candidate): doesn't apply.
- **28** (SDS only adds to the record): doesn't apply.
- **30** (everything from outside is checked before use): a configuration file's IDs and addresses
  are checked by their kinds before anything can use them.
- **32** (a setting can only narrow): `BitwardenId` narrows to the one form the code allows
  (`UUID_HEX`). Its limit says so in words, and a value that can't be read refuses.
- **33** (everything an instance runs is pinned): doesn't apply. No dependency is added.
- **34** (Make can't change what Verify checks): doesn't apply.
- **35** (the Warden's stop outranks everything): doesn't apply.
- **36** (a rolled-back change is held): doesn't apply.
- **37** (a model's work has a budget): doesn't apply. No model is called.

## Build qualities

1. **Every fact has one home:** `UUID_HEX` has one home, `identity_and_secrets/uuids.py`, with
   no alias left behind. Each setting is declared once.
2. **"Couldn't check" is never "fine":** a `Settings` that lacks a project setting raises
   `LookupError`. It never passes.
3. **One part does one job:** the kind is about 15 lines, and the settings module about 50.
4. **Parts talk through a stated contract:** the `Setting` kind contract, checked by `Declarations`
   (exact kind in `KINDS`) and by the rule tests.
5. **Tests prove behavior, and they run:** each was seen failing before the code, and passes now.
6. **Nothing dead stays:** I deleted `modules/uuids.py`. The settings have no caller yet, by the
   handoff's design. The wiring piece adds the caller.
7. **A document says what the code does:** the docstrings are updated. The two exceptions are the
   planned start caller and the moved test's docstring, both listed under Concerns.
8. **A standard that matters is checked by a machine:** the kind's limit is enforced by
   `read_settings`, and `make check` passes.

## Standards followed

- **Code Brain 4** (never swallow an exception): nothing is caught. A wrong type, a bad value, an
  equal pair, and a missing setting each become a refusal by name or a raised `LookupError`.
- **Code Brain 5** (never log or echo secrets): no refusal repeats a value, and the rule 23 tests
  assert this.
- **Code Brain 3** (structured JSON logs): doesn't apply. No log line is added.
- **Code Brain 8** (no internals in an answer): problems name the setting and the limit, never an
  error's text or a value.
- **BWS standards:** the settings hold Bitwarden IDs only. The access token isn't a setting, and
  there's no token in any file. Test IDs are made at run time.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff's checks and formatting
  pass, I used the repository's `make check`, and there's no suppression comment.
