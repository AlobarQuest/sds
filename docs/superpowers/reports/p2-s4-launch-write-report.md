Outcome: done

# p2-s4-launch-write: the landlord's write ask (D-169; launch, piece L6b)

## What I built
- `identity_and_secrets/landlord_launch_write.py`: the contract, stated once. It holds `WRITE_PATH` (`/v1/launch/write`), `WriteAsk` (checks the step and the files; its `repr` shows only paths), `checked_files`, `Write`, `WriteAnswer` (written / running / path refused with the path / gone / refused / couldn't check; `__bool__` raises), `write_permit_for`, and `write_answer_from`. Keys, caps, statuses, `is_a_writers_path`, `check_whole`, `check_rest`, and the refusal are imported, not copied.
- `LandlordCaller.write_files(*, launch, step, files)`, built as `run_in_launch` is. The order is: check the ask, refuse a launch name of another shape, read the credential, check that no path or content holds the credential, send through `_send` with its own permit, read the reply, scrub the credential from the reason. `_read_holds` became `_changes_hold`, which the read-out and the write share.
- In `landlord_launch_run.py`: `is_the_run` now takes a `Stepped` protocol (a launch and a step), and the strict comparison it made is now `the_same`, so the write's reply checks use the same code.
- Docstrings: six launch asks, naming `landlord_launch_write`, in `landlord.py`, `landlord_replies.py`, `landlord_launch.py`, `landlord_launch_run.py` (also: a run's step shares its sequence with a write's), `landlord_launch_read.py`, and `__init__.py`.
- Tests in `tests/identity_and_secrets/landlord/launch_write/`: `conftest.py`, `test_write.py`, `test_write_ask.py`, and `test_rule_{21,23,25,26,30}.py`, 213 tests. They were committed before the code (`97ff256`, then `81b364b`).
- Pre-authorized assertion changes: `landlord/test_rule_26.py`'s two public-name lists gain `"write_files"`; `landlord/test_rule_21.py`'s `vars(caller)` set gains `"_write_permit"`. The stand-in in `landlord/conftest.py` gains `WRITE_PATH`, `writes`, and `refused_paths`, and runs and writes now share one sequence of steps. No other existing assertion changed.

## Checks
- `make check`, local, on `dbbfbb2`: lint, format, types, areas (`1293 files of code`), words (`1302 files`), secrets (`1546 files, and 3240 versions of files and 255 commits`), secret files, pins, and exception text all passed. `recorded failures: 0 failed`. Tests: `17242 tests collected` (17,029 + 213). The only failures are the record tests that need a database. Those tests create roles and connect as them with no password, which needs trust auth on localhost TCP, and this machine's PostgreSQL doesn't allow it (W-573 hit the same). I used a throwaway database and a throwaway runner role; both are dropped. CI on the PR is the full run.
- **CI `make check` on PR #226, at `cce3900`** (later commits change only this report): `all checks: passed`; `tests: passed (17242 tests collected, 17242 passed)`; `recorded failures: 0 failed`; `areas: passed (1293 files of code)`; `words: passed (1302 files)`; `secrets: passed (1546 files, and 3241 versions of files and 257 commits)`.
- `code-standards risk`: `high-risk` (secrets paths), so I ran both reviews.
- `/code-review` (high): no correctness bug found; 5 nits. The mode one is under concerns. Two are under calls (`is_the_run`'s name; `checked_files` running twice, as `checked_command` does for a run). Two are recorded as concerns: a file and a folder at one path, and a step reused for the other kind of act.
- `vendor-review`: Claude and Codex ran, agy off by configuration. Both seats finished; 3 findings kept, 0 dropped. The tool refuses an `--out` inside the repository, so the review directory is its default under `~/.cache/code-standards/review/`, not under the worktree. Not approved as is, because of the mode finding below:
  - high, **reproduced** (claude and codex): a written reply's mode isn't checked. See concerns.
  - medium, cited (codex): the stand-in let a run and a write use one step. Fixed in `711ba9b`, with `test_rule_21_a_run_and_a_write_never_share_a_step`.
  - low, cited (claude): a file and a folder at one path go to the landlord. See concerns.

## Concerns
- **The mode isn't checked in a written reply.** The declared shape is `{path, blob}`, and a blob id leaves out the mode. Say a write asks for `bin/run` as 100755 and the landlord writes it as 100644, or answers an earlier act's reply. The answer is still written. A repro test fails on the current code, as the finding says. Fixing it means adding `mode` to the written entry, which changes HQ's declared contract, so I left it as written. HQ's call.
- The contract names no reply for a step that already holds the other kind of act (a write at a run's step). Such an ask gets the earlier act's reply, which the caller can only read as couldn't check, with no word for "pick a new step". I didn't add one, because it would change the contract.
- `checked_files` refuses only exact duplicate paths. A file at `a` and a file at `a/b` in one ask go to the landlord, and only its 409 refuses them.
- Rule 23 for the launch name: the credential's shape always has an underscore, which no launch name has. So a launch name that holds the credential is refused `not_a_name` before the credential is read, not couldn't check. Nothing is sent, and nothing repeats the credential. `test_rule_23_a_launch_that_holds_the_credential_is_refused_with_nothing_sent` holds this.

## Calls
- Enum names: `Write.WRITTEN`, `RUNNING`, `PATH_REFUSED`, `GONE`, `REFUSED`, `COULDNT_CHECK`, as in the handoff.
- `is_the_run` keeps its name, because `launch_run_call.py` (not mine to touch) imports it. Its type is widened to `Stepped`.
- `WriteAsk` checks the files itself, and the caller also passes `checked_files(files)`, mirroring `RunAsk` and `checked_command`.
- The written-reply checks give one reason for any path, kind, blob, or order that differs, and a separate reason for an entry of the wrong shape.

## Rules followed
- 5, 6, 11, 28, 35: don't apply. No stage, record entry, or lane is touched.
- 12, 18: wait for step 6, as the handoff says; no tests.
- 21: `launch_write/test_rule_21.py`. Asking again for a launch and step sends the same body and gets the same answer. The credential is read once for each ask, and the caller keeps none. Running, then asked again, gets written. A run and a write never share a step.
- 23: `launch_write/test_rule_23.py`. The credential goes only in Authorization. An ask whose path or content holds it is couldn't check, with nothing sent. No answer, reason, or `repr` shows the credential or a file's content.
- 25: `launch_write/test_rule_25.py`. The write is one POST to its own path, naming the launch, step, and paths. Its permit allows only that. Every other permit refuses it, and it refuses theirs.
- 26: `launch_write/test_rule_26.py` and the updated `landlord/test_rule_26.py`.
- 30: `launch_write/test_rule_30.py` has one case for each reply check: keys, launch, step and its type, entry count, order, shape, path, kind, blob, removed exactly `true`, a 409 path that wasn't asked, gone, refusal, and the credential's shape.
- 34, 37: don't apply. No model is called.

## Build qualities
1. One home for each fact: caps, keys, statuses, and checks are imported. `_changes_hold` and `the_same` are shared.
2. Every reply that isn't the contract's, and every failure, is couldn't check.
3. The contract file has one job and is about 260 lines.
4. The contract is stated in the docstring and checked by the rule 30 tests.
5. 213 new tests, written first.
6. Nothing dead: `_read_holds` was folded into `_changes_hold`.
7. Every docstring that counts the launch asks now says six.
8. Lint, types, areas, words, secrets, and exception text all run in `make check`.

## Standards followed
- Code Brain 5: no reason, answer, or `repr` holds the credential, the landlord's text, or content (rule 23 tests).
- Code Brain 4: the code adds no new `except`. Errors from `_send` become answers by name, as before.
- Code Brain 3: no log lines added.
- Code Brain 8: reasons never quote an error's text.
- Lesson 6: the credential goes only in the Authorization header, never the URL.
- Roads `linting-formatting`, `ci-gate`, `testing-strategy`: Ruff, pyright, and `make check`.
