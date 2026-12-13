Outcome: done

# Report: p2-s4-spec-form-read (W-564): the dependency's spec form at a commit, as one module call

Branch `hq/p2-s4-spec-form-read`, based on `origin/main` at `97ac8f5`. That was still the head of
`main` when I merged it before the final push.

## What I built

1. **The reader** (`src/sds/modules/github/reader.py`).
   - The contents decode is now one private helper, `_file_text(contents, path, what)`. It checks
     `type == "file"`, the expected path, `base64` encoding, the decoded size, and UTF-8, and gives
     the text. `_lock_entries` uses it. Every reason the lock read gives is the same, byte for
     byte: each one names `what`, and for the lock read `what` is "the lock file". The lock read's
     tests pass unchanged.
   - New: `manifest_text(commit) -> GitHubAnswer[str]` reads the root `package.json`, which is
     `MANIFEST`. It checks the commit with `a_commit` first.
   - Not there, as HQ answered (option A): a 404 for the manifest is not there only after one GET
     of `commits/<commit>`, with the same token and permit, names that commit. This is
     `_prove_commit`, the same proof `check_run` and `workflow_runs` use. Any other reply,
     including a 404 for the commit, is couldn't check.
   - To read a 404 without raising, I split `_send_get` into `_send`, which gives the raw `Reply`,
     and `replies.object_from`. Every other read still goes through `_send_get` and behaves as
     before.
   - The text is only ever the answer's value. It's never in `asked` or `reason`.
   - The module docstring gains a paragraph on the manifest read, and its rule now says "A 404
     alone never does".
2. **The call** (`src/sds/modules/toolchain/spec_form_call.py`), shaped like
   `locked_version_call.py`.
   - Its constants are `MODULE = "toolchain"`, `WHAT`, `ASK_KEYS`, `REPLY_KEYS`, `WITH_FORM` and
     `WITH_REFUSAL`, and its functions are `ask`, `asked`, `reply` and `read_reply`. It imports
     `json_object` and `commit_in` from `_call_json`.
   - The ask is exactly `{"name", "commit"}`. The name is checked by `a_dependency_name`, the
     check `npm.py` itself imports.
   - The reply is `{"name", "commit", "answer"}`, plus `form` (the `SpecForm`'s value) for a form,
     or `refusal` (the `Refusal`'s value) for a refusal.
   - `read_reply(text, ask_text)` is strict. Any other shape, a missing or extra key, a name or
     commit other than the ask's, or a value outside its enum raises `CouldntCheck`, with fixed
     words that never repeat the reply.
3. **The module's side** (`src/sds/modules/toolchain/spec_form_read.py`).
   - `spec_form_at(name, commit, reader) -> SpecFormAnswer`. The reader only has to satisfy a
     `ManifestReader` Protocol, which holds `manifest_text`.
   - Not there gives `NO_MANIFEST`, and couldn't check stays couldn't check. Otherwise the text
     goes to `npm.spec_form`: a `SpecForm` gives `FORM`, a `Refusal` gives `REFUSED`, and its
     `CouldntCheckError` gives `COULDNT_CHECK`, with a comment saying why that isn't swallowed.
   - `SpecFormAnswer` is a frozen dataclass whose `__post_init__` checks that each answer holds
     only its own field. Its `repr` holds no text. `SpecFormRead` is the four-case enum.
4. **Docs.**
   - `modules/toolchain/__init__.py` and `modules/__init__.py` name the new call in their takes-in
     and gives-out lines.
   - `modules/github/__init__.py` names `manifest_text`.
   - `modules/__init__.py` gains the model station's takes-in and gives-out lines, copied by meaning
     from `model_station/__init__.py`.

### Small choices I made

- **`MODULE = "toolchain"`.** The toolchain package declared no module name, so I declared this
  one constant in `spec_form_call.py`, next to the call that uses it. `files_changed_call.MODULE`
  sits in the GitHub module's first call file in the same way.
- **Where the enum and the answer live.** `SpecFormRead` and `SpecFormAnswer` live in
  `spec_form_read.py`, and the call imports them, as `round_write_call` imports from
  `round_write`. So there is no cycle.
- **The function's signature.** It is `spec_form_at(name, commit, reader)` rather than taking the
  ask's tuple, and it checks both again (`ValueError`) before reading.
- **No reason is kept.** A couldn't check answer carries no reason, because the reply holds none.
- **`read_reply` takes the ask's text.** It reads it with `asked`, so a bad ask is the caller's
  mistake and raises `ValueError`. The docstring says so.

### Scope amendment (from HQ's answer)

- `src/sds/checks/word_exceptions.toml` gets one `[[exception]]`: file
  `src/sds/modules/github/reader.py`, phrase `MANIFEST: Final = "package.json"`, reason "npm names
  its manifest so; this is the one place the name is written." HQ authorized exactly this entry.
  It is the only change to that file.

### Pre-authorized assertion change

- `tests/modules/github/test_rule_25.py`: `manifest_text` is added to `READS`, the list of the
  reader's public names. No other existing assertion changed.

## Tests and checks run

- **Written before the code they guard:**
  - `tests/modules/github/test_manifest_text.py` (new) covers:
    - the text, including non-ASCII text;
    - the GET path and query, with no body;
    - no text in `asked` or `reason`;
    - each wrong type, path, encoding, size, or content, a directory listing, a body that isn't
      UTF-8, a 500, and a sender failure, each couldn't check;
    - a bad commit, refused before anything is sent;
    - a 404 at a commit GitHub shows is not there;
    - a 404 where the commit read is a 404, another commit, a 500, or a 403 is couldn't check;
    - no commit read after a 200.

    The fake GitHub and `Made` come from `tests/modules/github/conftest.py`, with two helpers added
    there: `manifest_contents` and `on_manifest`.
  - `tests/modules/toolchain/spec_form/` (new): `conftest.py` holds the stand-in reader.
    - `test_spec_form_read.py` covers each `SpecForm`, each `Refusal` (`NAME_NOT_NPMS_FORM` can't
      be reached, because the name is checked before the read, and a test asserts that), no
      manifest, couldn't check from the read and from `spec_form`, bad inputs, and
      `__post_init__`.
    - `test_spec_form_call.py` covers the ask's round trip and refusals, and every reply shape's
      round trip.
    - `test_through_the_reader.py` runs the real reader over the fake GitHub: a form, a 404 with
      the commit proven (no manifest), and a 404 with the commit a 404 or a 500 (couldn't check).
    - `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py` and `test_rule_30.py` hold the rules.
  - These new files hold 154 tests.
- **`tests/modules`:** all pass locally.
- **`make check` locally,** with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_564`, a
  database I created with `createdb`:
  - lint, format, and types: passed.
  - areas: passed (1202 files of code). words: passed (1211 files). secrets: passed (1436 files,
    and 2974 versions of files and 235 commits). secret files, pins, and exception text: passed.
  - tests: failed, with **15,674 collected** and 14,522 passed. `recorded failures: 0 failed`.
  - Every failure is this host's `fe_sendauth: no password supplied` (2,298 `OperationalError`s),
    the same host problem earlier workers reported. The one `AssertionError`,
    `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`, comes from the same cause
    inside its nested copy's test run.
- **CI on the PR** (#206, run 49055795641, `make check`: pass), from its log:
  - tests: passed, **15,674 collected, 15,674 passed** (15,431 at `97ac8f5`).
  - `recorded failures: 0 failed`.
  - areas: passed (1202 files of code).
  - words: passed (1211 files).
  - secrets: passed (1436 files, and 2975 versions of files and 238 commits).
  - `all checks: passed`.
  - The push that adds these lines changes only this report.
- **`code-standards risk`:** `normal`, so no vendor review.
- **`/code-review`** (medium) gave four nits:
  - **`read_reply`'s `ValueError` for a bad ask wasn't documented.** Fixed in the docstring.
  - **`__post_init__`'s checks "unreachable".** Wrong: a non-`SpecForm` form on another answer
    reaches them. I reordered them to read plainly and added test cases for that.
  - **`_case` copies `_call_json.case_in`.** Kept, and listed under concerns.
  - **A token that can read commits but not contents.** Not possible: GitHub's "get a commit"
    endpoint needs the same Contents read permission. A `package.json` that is a directory comes
    back as a 200 listing, which is couldn't check, and a test holds that.

## Files changed

- `src/sds/modules/github/reader.py`
- `src/sds/modules/github/__init__.py`
- `src/sds/modules/__init__.py`
- `src/sds/modules/toolchain/__init__.py`
- new: `src/sds/modules/toolchain/spec_form_call.py` and `src/sds/modules/toolchain/spec_form_read.py`
- `src/sds/checks/word_exceptions.toml` (the scope amendment)
- tests: `tests/modules/github/conftest.py`, `tests/modules/github/test_rule_25.py`, new
  `tests/modules/github/test_manifest_text.py`, and new `tests/modules/toolchain/spec_form/*`

## Self-review

- `npm.py`, `locked_version_call.py`, `_call_json.py` and `round_write_call.py` are unchanged.
  Nothing in `orchestrator/`, `make/`, the record, or the other listed paths is touched.
- The lock read's reasons are unchanged word for word, and its 404 is still couldn't check.
- There are no suppression comments, no logging, and no new dependency.
- HQ's answered question file was committed by mistake in one commit and untracked in the next.
  It isn't in the PR's diff.

## Concerns

- **`_case` in `spec_form_call.py` nearly copies `_call_json.case_in`** (build quality 1).
  `case_in`'s fixed message says "when it's refused", which is wrong for a form or an answer, and
  `_call_json.py` was read-only for this piece. A later piece that owns `_call_json.py` could add a
  `key` parameter to `case_in` and drop `_case`.
- **The toolchain module uses the GitHub module's `CouldntCheck` and `_call_json`,** as the handoff
  asks, and `npm.py` already imports from `modules.github.reader`. If the toolchain grows calls of
  its own, these helpers may belong in a place both modules share.
- **I left the local test database `sds_test_hq_w_564` in place.** Drop it with
  `dropdb sds_test_hq_w_564`.

## Rules followed

- **5** (the flow runs one way): no stage or flow is touched. Doesn't apply.
- **6** (every stage is accounted for): no stage or record is touched. Doesn't apply.
- **11** (the record names who acted): no record entry is written. Doesn't apply. The call names
  its module as `MODULE`.
- **21** (a retry is always safe): the read only reads. Held by
  `tests/modules/toolchain/spec_form/test_rule_21.py::test_rule_21_asking_twice_gives_the_same_reply`,
  over each kind of answer.
- **23** (a secret never appears in a log or the record): held by
  `spec_form/test_rule_23.py::test_rule_23_no_answer_or_reply_holds_the_manifests_text`. It
  builds a secret at run time in a URL spec, a description, workspaces, and broken JSON, and
  checks it isn't in the reply, the answer's `repr` and `str`, or the read-back `repr`. The reader
  still scrubs the token from reasons, and `test_manifest_text.py` checks that no reason holds the
  manifest's text.
- **25** (a module acts only on what its work names): held by `spec_form/test_rule_25.py`. It
  checks that only the asked commit is read, that the reply names the ask's dependency and commit,
  that the form is the named dependency's, and that a reply for another one is refused. For the
  GitHub side, `tests/modules/github/test_rule_25.py` lists `manifest_text` among the reader's
  reads, and `test_manifest_text.py` checks it is a GET with no body under the one repository.
- **28** (SDS only adds to the record): no record is touched. Doesn't apply.
- **30** (everything from outside is checked): held by `spec_form/test_rule_30.py`, with one test
  for each check `read_reply` makes. GitHub's contents reply is checked by `_file_text` and tested
  in `test_manifest_text.py`. The manifest's own shape is `npm.spec_form`'s, from sds #203.
- **34** (Make can't change what Verify checks): no model is called and nothing changes Verify's
  checks. Doesn't apply.
- **35** (the Warden's stop outranks everything): no stage or act is touched. Doesn't apply.
- **37** (a model's work has a budget): no model is called. Doesn't apply.

## Build qualities

1. **One home.** The contents decode has one home, `_file_text`, which the lock read and the
   manifest read share. `MANIFEST` is written once. The name check is `a_dependency_name`, by
   import. The one near-copy, `_case`, is listed under concerns.
2. **Couldn't check is never fine.** A 404 is not there only when the commit is proven to exist,
   and everything else is couldn't check. `spec_form`'s `CouldntCheckError` becomes
   `COULDNT_CHECK`, never a form.
3. **One part, one job.** The reader reads the text, `spec_form_read` turns it into an answer, and
   `spec_form_call` writes and reads the text sent between them.
4. **A stated contract, checked.** The ask and reply are stated in `spec_form_call`'s docstring and
   checked strictly by `read_reply` and tested. `SpecFormAnswer.__post_init__` checks the answer's
   shape. The reader's side is a `Protocol`.
5. **Tests prove behavior, and they run.** 154 new tests: stand-in and real-reader paths, every
   answer, and every check.
6. **Nothing dead.** Every answer is reachable, and `NO_MANIFEST` through the proven 404.
7. **Docs say what the code does.** The reader's docstring, now with "a 404 alone", the package
   docstrings, and the call's docstring were updated with the code.
8. **Checked by a machine.** The words, areas, exception text, and secrets checks pass on the new
   files.

## Standards followed

- **Code Brain 5** (never log or echo secrets): the token goes only in the Authorization header,
  through the outbound guard, and is scrubbed from reasons. No answer, reply, or `repr` holds the
  manifest's text, as the rule 23 tests show.
- **Code Brain 4** (never silently swallow an exception): each `except` gives a named answer, with
  a comment saying why it isn't swallowed. These are `spec_form_read`'s `CouldntCheckError`, the
  base64 and UTF-8 decode, and `_named`'s `ValueError`.
- **Code Brain 3** (structured logs): no log line was added.
- **Code Brain 8** (no internals in an answer): reasons are fixed words. No exception's text
  reaches a reply.
- **Lesson 6** (a credential goes only in a header): the reader's URL holds only the path and
  `ref`.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and the type
  check pass. `make check` is the gate, run in CI. The tests are behavior tests through the real
  reader and fake GitHub, plus stand-ins.
