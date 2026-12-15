Outcome: done

# Report: the placed credential read from a file (D-168, first piece)

Worker W-579. Branch `hq/p2-s4-placed-file`, from `origin/main` at `266eccc` (sds #218). `origin/main` hadn't moved
at the final merge, so the merge before the push brought nothing in.

## What I built

- **`PlacedFile`, in the new `src/sds/identity_and_secrets/placed_file.py`,** satisfies `PlacedCredential`. Its
  constructor takes the file's path (a `pathlib.Path`). It declares no fixed path. It has `__slots__ = ("_path",)`, so
  the path is the only thing it ever holds.
- **`read()` reads the file anew at each call** and always returns a `CredentialAnswer`:
  - `os.lstat` raises `FileNotFoundError`: `Read.NOT_THERE`. This covers a missing file and a missing directory.
  - The last path component is a symlink (`lstat`): couldn't check, "is a symlink". The file is then opened with
    `O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC`. A symlink swapped in between the `lstat` and the open makes the
    open fail. `O_NONBLOCK` stops the open from waiting when a pipe sits at the path.
  - Any other `OSError` on open: couldn't check, "couldn't be opened: <error type>".
  - On the opened descriptor (`os.fstat`), in this order: not a regular file, not owned by `os.geteuid()`, any write
    bit, any group or others bit. Each gives couldn't check with a reason that names which.
  - The read runs to one byte past the cap. An `OSError` while reading gives couldn't check, "couldn't be read:
    <error type>".
  - An empty file, a file larger than `LARGEST_FILE` (4096 bytes, declared once), and bytes that aren't UTF-8 are each
    couldn't check with a reason.
  - Text with space around it is couldn't check, "the placed file has space around its value". This is checked with
    `text != text.strip()` and nothing is trimmed (HQ's answer, option A; see Scope).
  - Otherwise `Read.THE_VALUE`, holding the file's whole text as a `SecretValue`.
  - Every reason is a fixed phrase, or a fixed phrase plus an exception's type name. None holds the value, the file's
    content, or the path. The descriptor is closed in a `finally`.
- **Docstrings:**
  - `landlord_replies.py`: `PlacedCredential` now says `PlacedFile` (`placed_file`) reads it and the wiring passes the
    path.
  - `identity_and_secrets/__init__.py`: its docstring doesn't list files, so I added a paragraph saying what the placed
    file takes and gives out.

## Scope: where this departs from the handoff

- **A trailing newline is couldn't check, not refused by shape.** The handoff asked for the text to come back as the
  value byte for byte, and for `read_credential` to then refuse it by shape. That can't be built: `SecretValue`
  (`values.py`) raises `ValueError` for text with space around it. I asked HQ, and HQ chose option A: `PlacedFile`
  gives couldn't check with "the placed file has space around its value", and `read_credential` gives "the landlord
  credential couldn't be read". `values.py` is unchanged. The outcome is still couldn't check, never a pass.
- **The vendor-review directory isn't under the worktree.** `review-prepare` refuses an `--out` inside the
  repository ("--out must be outside the repository"), so the review ran in the default cache directory. I deleted
  that directory when I finished.

## Tests and checks

- **Tests first, in separate commits:**
  - `5b8623f` added the tests.
  - `8f30785` fixed two of my own new tests before any code. A write-only `0o200` file can't be opened, so it can't
    test the write bit. And a second file needed its own name.
  - `318bae8` added the code.
  - `a7c9c34` and `d77fece` added the space-around test (the second gives it ids, so the made-up value doesn't appear
    in test ids). `5df33c4` added its code.
  - The space-around tests failed (5 failed) before `5df33c4` and pass after it.
- **New folder `tests/identity_and_secrets/placed_file/`, 46 tests:**
  - `test_placed_file.py`, ordinary tests:
    - A good `0o400` file gives the value, and `read_credential(PlacedFile(path))` gives it too.
    - A missing file, and a missing directory, are not there.
    - Each of these is couldn't check: a symlink to a good file, a dangling symlink, a directory, a pipe (and the read
      doesn't wait), modes `0o600`, `0o644`, `0o440`, `0o404`, `0o410` and `0o401`, another owner, a file that can't
      be opened, an empty file, a file over the cap, a file far over the cap, and non-UTF-8 bytes.
    - A file at exactly the cap is read.
    - A rotated value is read anew (D-168). A file placed after a read found none is read. A file removed after a
      read is not there.
    - No descriptor is left open (`/proc/self/fd`).
    - Space around the value (newline, CRLF, leading space, tab) is couldn't check, and `read_credential` gives
      "couldn't be read". So is a file holding only a newline.
  - `test_rule_23.py`: after a read, the only attribute is the path. No repr holds the value. No reason holds the
    value, the marked directory's name, or the path.
  - `test_rule_26.py`: the only public name is `read`. There's no `__dict__`, and the only slot holds the path. It
    satisfies `PlacedCredential`.
  - `test_rule_30.py`: each failing file is never the value, and `read_credential` refuses it. A symlink is never
    followed. Another owner's file is never the value. A value not of `LANDLORD_CREDENTIAL`'s shape is read, then
    refused by shape.
- **The owner test isn't skipped.** It monkeypatches `os.geteuid` so the file's owner differs, and runs without root.
  The "can't be opened" test (mode `0o000`) skips only when the user can read any file (root). Here it ran.
- **Rule 26's existing landlord test** (`tests/identity_and_secrets/landlord/test_rule_26.py`) passes unchanged.
- **Collected tests:** 16,884 at `266eccc`; 16,930 on this branch (+46).
- **`make check`:** see "Final check" below.

## Reviews

- **`code-standards risk`:** `high-risk`. The `secrets` rule matched every changed file.
- **`/code-review` (medium):** no blocking defect, and four nits. My response to each:
  1. Parent directories are followed. This is the same as the vendor finding below; carried as a concern.
  2. An owner execute bit (`0o500`) is accepted. Kept: the handoff lists the checks (write bits, group or others), and
     an execute bit grants no other user access.
  3. `NotADirectoryError` gives couldn't check, not not there. Kept: only "the file isn't there" is not there, and a
     path through a file is a wrong placing, not an absent one.
  4. The `lstat` before the `O_NOFOLLOW` open is redundant. Kept on purpose: the code matches on exception types only,
     so it can't read `ELOOP` from the open's `errno`. The `lstat` gives the "is a symlink" reason, and the open still
     refuses a symlink swapped in afterwards.
- **`vendor-review`:** seats claude (approve) and codex (needs-attention); agy off by configuration. Both seats ran, so
  the review is complete. **It did not approve.** One finding was kept, cited by both seats and merged:
  - Codex rated it high, Claude rated it low: a symlinked parent directory is followed, since `O_NOFOLLOW` and the
    `lstat` cover only the last component.
  - **Reproduced:** a test in the review's `repro/` directory puts a good `0o400` file in `elsewhere/`, links
    `placed -> elsewhere`, and reads `placed/credential`. It fails with
    `assert <Read.THE_VALUE: 'the value'> is <Read.COULDNT_CHECK: "couldn't check">`.
  - **Not fixed here:** see Concerns. No findings were dropped.

## Files changed

- `src/sds/identity_and_secrets/placed_file.py` (new)
- `src/sds/identity_and_secrets/landlord_replies.py` (the `PlacedCredential` docstring only)
- `src/sds/identity_and_secrets/__init__.py` (the docstring only)
- `tests/identity_and_secrets/placed_file/conftest.py`, `test_placed_file.py`, `test_rule_23.py`, `test_rule_26.py`,
  `test_rule_30.py` (new)
- This report.

## Self-review

- Each check runs on the opened descriptor, and the same descriptor is read, so the checks and the read see one file.
- Each caught `OSError` or `UnicodeDecodeError` becomes couldn't check with a reason and a "Not swallowed" comment.
  Nothing matches on exception text.
- `_refusal`, `_contents`, and `_checked` are module functions, and `PlacedFile` holds only the path. The file is
  105 lines.
- The made-up values are joined at run time in the tests' `conftest.py`, as the landlord tests do, and their test ids
  don't print them.
- Small choices the model leaves open:
  - The cap is 4096 bytes.
  - The order of the descriptor checks: type, owner, write bit, group or others.
  - `O_NONBLOCK`, so a pipe can't hang the read.
  - `NotADirectoryError` and other open errors are couldn't check.
  - An owner execute bit is allowed.

## Concerns

- **A symlinked or writable parent directory is trusted** (vendor-review's kept finding, reproduced). `PlacedFile`
  refuses a symlink only at the path's last component. Someone who can redirect a parent directory could point the
  path at another file the process's user owns with mode `0o400`.
  - I didn't widen this piece to fix it. The fixed paths are the wiring's (a later piece, which the handoff names as
    out of scope), and the right control depends on them. Refusing every symlinked ancestor would refuse ordinary
    layouts (`/var/run -> /run` on Linux, `/var -> /private/var` on macOS, where `tmp_path` lives).
  - The likely control, for the wiring piece: place the file in a directory that only the landlord or root can write,
    and check each parent's owner and mode, or walk the path with `dir_fd` and `O_NOFOLLOW` from a trusted root.
  - HQ should decide whether that belongs to the wiring piece or to a follow-up of this one.
- **Not covered by the handoff's Standards:** none. No log line was added (Code Brain 3 didn't apply), and no road
  exists for secrets.
- **HQ's answered-question file is left out of the PR.**
  `docs/superpowers/reports/p2-s4-placed-file-question-answered.md` is in the worktree, untracked. The handoff says to
  leave no question file in the PR, so I didn't commit it.

## Rules followed

- **5 (the flow runs one way):** not touched; this is a source the landlord caller reads. Applies only as context.
- **6 (every stage is accounted for):** not touched; no stage or record changes.
- **21 (work never waits silently; a retry is safe):** `read()` never waits. `O_NONBLOCK` stops a pipe from blocking
  the open, the read stops at the cap, and every failure is an answer. A second read is harmless: it reads anew and
  holds nothing (rotation test).
- **25 (a module acts only on what its work names):** `PlacedFile` reads only the one path it's given, and writes or
  deletes nothing.
- **30 (outside input is checked before use):** the landlord's file is checked for type, symlink, owner, mode, size,
  encoding, and space around it before it's a value. `read_credential` then checks its shape (`test_rule_30.py`).
- **9, 10, 27, 34, 36 (Verify, Release, Watch and report):** not touched. No candidate, acceptance, release, or hold
  changes.
- **11 (the record names who acted), 28 (the record is only added to):** not touched; nothing is written to the record.
- **37 (a model's budget):** not touched.
- **12 (an instance holds only its own client's secrets):** the source reads the one credential at the path the wiring
  gives the instance, and keeps nothing.
- **18 (no instance holds the full hosting credential):** the file holds the instance's landlord credential, not the
  hosting credential. Unchanged.
- **19 (a member's app can't reach its instance):** not touched.
- **23 (a secret goes from the store to what uses it):** the value goes from the file to a `SecretValue` and nowhere
  else. No attribute, repr, or reason holds it (`test_rule_23.py`).
- **26 (each part has only the access its job needs):** `PlacedFile` offers only `read` and holds only the path
  (`test_rule_26.py`). The file must be the process's own and closed to group and others. Rule 26's existing test
  still finds `PlacedCredential` named only inside `identity_and_secrets/`.
- **14 (instances differ only in settings and secrets):** the path is passed in, and no path or setting is declared.
- **15 (one repeatable creation process), 33 (everything is pinned):** not touched; no dependency added.
- **35 (the Warden's stop outranks everything):** not touched.

## Build qualities

1. **One home:** the cap is declared once as `LARGEST_FILE`, and the tests import it. The credential's shape stays in
   `LANDLORD_CREDENTIAL`, read only through `read_credential`.
2. **Couldn't check is never fine:** every failure is `Read.COULDNT_CHECK` with a reason, and a missing file is
   `Read.NOT_THERE`. Neither reaches a value, and `read_credential` turns both into a reason.
3. **One part, one job:** one class that reads one file. 105 lines.
4. **A stated contract, checked:** `PlacedCredential` and `CredentialAnswer`. `test_rule_26.py` checks that
   `PlacedFile` serves as a `PlacedCredential`, and the tests run its answers through `read_credential`.
5. **Tests prove behavior and run:** 46 tests on real files under `tmp_path`. The space-around tests were seen failing
   before their code.
6. **Nothing dead:** no unused branch or name.
7. **Documents say what the code does:** the module, `PlacedCredential`, and area docstrings were updated.
8. **Checked by a machine:** the rule tests run in `make check`.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** each caught `OSError` (open, fstat, read) and
  `UnicodeDecodeError` becomes couldn't check with a reason. Each has a "Not swallowed" comment, as `read_credential`
  does. `FileNotFoundError` is not there.
- **Code Brain 5 (never log or echo secrets):** no reason, repr, or exception text holds the value. A reason names
  only an error's type, never its text (which holds the path). Tested in `test_rule_23.py`.
- **Code Brain 3 (structured JSON logs):** no log line added.
- **Security standards (BWS secret handling):** no secret is printed, logged, or committed. The test values are made
  up and joined at run time. No real credential was used and no network call was made.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:**
  - Ruff check and format are clean, and no suppression comment was added.
  - `make check` is the gate.
  - Tests run on real files, with only `os.geteuid` monkeypatched for the owner case.

## Final check

- **CI, on `1a63fc9` (the report commit; the merge of `origin/main` before it brought nothing in):** the `make check`
  job of run 49618120723 on PR #222 passed. It gave `tests: passed (16930 tests collected, 16930 passed …)`,
  `recorded failures: 0 failed`, and `all checks: passed`. The only commit after `1a63fc9` changes this report.
- **Locally, on `1a63fc9`:** `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_579 make check` ended
  `all checks: failed: tests`. Every other check passed: lint, format, types, areas (1273 files), words (1282 files),
  secrets (1522 files, 3169 versions of files, 254 commits), secret files, pins, exception text, and
  recorded failures (0 failed). The outer run collected 16,930 tests, and one failed:
  `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`. The cause is this machine's PostgreSQL, not the
  change:
  - Its `pg_hba.conf` trusts only the `devon` role over TCP, and asks every other role for a password.
  - The record's tests connect as roles they create without one, so they fail with `fe_sendauth: no password
    supplied`.
  - `tests/instance/web/test_health.py`, which this change doesn't touch, fails the same way when run alone.
  - I didn't change the server's configuration. CI is the proof for the tests.
- **Test database:** I created `sds_test_hq_w_579` with `createdb` and dropped it when I finished.
