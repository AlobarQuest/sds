Outcome: done

# Report: the uv version check reads every setup-uv step, and the tests run in parts

This PR replaces #331 and holds all its commits. #331's own report is `sds-ci-split-tests-report.md`.

## What I built

- **The uv version check** (`src/sds/checks/uv_version_check.py`) finds a setup-uv step with `uses:` on the dash's line, or on a later line after an anchor, a `name:`, a comment, or another key. The version may come before or after `uses:`, and only one under `with:` counts. A step with no version is failed.
- **Never passed over.** Any line that names the action, outside a comment line, in a form the check can't place in a step is couldn't check: a flow mapping, a quoted key, a value on the next line, or no dash.
- **One home for the workflow files.** `src/sds/checks/workflows.py` lists them, `.yml` and `.yaml`, for this check and the image pins check. No workflow is couldn't check in both.
- README says when the check gives couldn't check.

## Where else I looked

- `image_pins_check.py` reads every line that names `uses`, on the dash's line or not, and fails one it can't read. It needs no steps, so only its file list is shared.
- `image_names.py` reads `image:` and `container:` the same way, on any line. No change.
- No other check in `src/sds/checks/` reads a workflow's steps.

## Checks, with results

- `make check` on the merged code, 2 parts side by side: `all checks: passed`, 22,856 tests, 13 min 34 s. The uv version check read 4 places, `check.yml`'s step among them. Only this report was added after it; `make check-others` was run again with the report in the tree and passed.
- Tests: each of 7 step forms with the right version, another version, and no version; 4 forms that can't be placed; a version under `env:`; a `.yaml` workflow; and no workflow.
- A test reads the repository's real workflows and proves that the check read every `astral-sh/setup-uv@` line in them, `check.yml`'s included. With the old check put back it failed, as it must; then I restored the new one and it passed.
- `code-standards risk`: high-risk, because of #331's CI files; this round alone is normal. Vendor review of the whole diff: Claude and Codex ran, agy off by configuration. Codex had no finding on this round's code and two on #331's, below. `/code-review` wasn't run separately.

## Concerns

Both are in #331's code, which this round was told not to change. I reproduced each with a failing test outside the repository.

1. **A test run twice inside one part passes** (medium, `pytest_answer.py`). `judge` counts parts, not runs, so it sees a test that two parts ran, but not one that a single part ran twice. Nothing in the repository makes pytest do that today.
2. **A part's stored results hold a failed test's traceback and output** (Codex: high, `pytest_report.py`), and are kept 7 days. I rate it lower: `check.yml` uses no repository secret, its database has no password, and the job's log already prints the same text for a failure. A recorded failure's text is in the results only; the list is empty now.

The handoff's rules and the repository's CLAUDE.md don't disagree on anything this change touches.

## My calls

- The check reads `.yaml` workflows too, because GitHub does.
- A line that names the action in any unread form is couldn't check, even in a `run:` script: that's safer than guessing.
- Only a `version` under `with:` counts, so one under `env:` can't stand in for it.
- The action's name matches in any letter case, as GitHub matches it.

## Rules followed

- 5, 6, 10, 16, 27, 11, 28, 35: don't apply; no stage, acceptance, candidate, record, or switch changes.
- 21: every job and pytest run keeps its time limit, and the check can be run again safely.
- 30: a workflow is checked as it's read, and what can't be read is couldn't check.
- 9: every test still runs once across the parts, and the last job is still named `make check`.
- 34: the checks are the repository's own; nothing Make produces changes them.
- 23: no secret is used, passed, or printed.

## Standards followed

- Code Brain 3: no logging added; answers go to stdout as the other checks' do, as text and not JSON.
- Code Brain 4: no exception is swallowed; a file that can't be read is couldn't check.
- Code Brain 5: only file names, line numbers, and versions are printed.
- Infra Brain 3: no image changed; every one stays pinned by digest.
- Infra Brain 2, 591-593: no secret in the change; the secrets check passed.
- STANDARDS.md: no suppression comment added; lint, format, and types passed.
