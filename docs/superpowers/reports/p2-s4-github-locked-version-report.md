Outcome: done

# Report: the GitHub module reads a dependency's locked version (D-123, D-124; piece 4b-2b-1)

Worker W-436, branch `hq/p2-s4-github-locked-version`, from `origin/main` at `dedc5d4`. `origin/main`
was merged before the final push; it hadn't moved.

## What I built

- **The read.** `GitHubReader.locked_version(commit, name) -> GitHubAnswer[str]` in
  `src/sds/modules/github/reader.py`. It sends one GET to
  `/repos/<owner>/<repo>/contents/package-lock.json?ref=<commit>`, through the outbound guard and the
  reader's permit, with the shared `HEADERS` unchanged. The repository-relative path is built from
  `CONTENTS` and `LOCK_FILE`.
  - The answer is the non-blank text at `packages["node_modules/<name>"].version`, in a lock file
    whose `lockfileVersion` is the integer 2 or 3.
  - Not there: the whole, valid lock file has no `node_modules/<name>` key. A nested copy at another
    path doesn't count.
  - Couldn't check, each with a fixed reason that never repeats the file name, the dependency name,
    a version, or the file's text:
    - Any reply but 200, including a missing file's 404.
    - A `type` other than `file`, or a `path` other than the lock file.
    - An `encoding` other than `base64`. This covers GitHub's reply for a file larger than 1 MB.
    - `content` that isn't base64 (non-ASCII text included), or that decodes to a length other
      than `size`.
    - Bytes that aren't UTF-8, or that don't decode to one JSON object. NaN, a duplicate key, and
      deep nesting are refused too.
    - Another lock file version.
    - An entries key that is missing or isn't an object.
    - An entry that isn't an object, or that has no non-blank version text, such as a `link` entry.
- **The name check.** `a_dependency_name` and `DEPENDENCY_NAME` in `reader.py` are its one home, and
  the call imports them. A name that isn't in npm's form raises `ValueError` before anything is sent,
  and the message doesn't repeat the name.
- **The call.** `src/sds/modules/github/locked_version_call.py` has `ask(name, base, commit)`,
  `asked(text)`, `reply(name, base, commit, at_base, at_commit)`, and
  `read_reply(text, name, base, commit) -> (base's read, commit's read)`.
  - The reply holds `name`, `base`, and `commit`, plus `at_base` and `at_commit`. Each side is
    `{"answer": …}`, with `"version"` only when the answer is the answer.
  - A side of couldn't check holds no version and no reason. When read back, it gets the fixed
    `COULDNT_READ` reason.
  - Not there is a legitimate answer on each side.
  - Any other shape makes both sides couldn't check, with the same fixed reason. That includes a key
    more or less, at the top level or in a side, and another name, base, or commit.
  - The text is compact JSON, so the same reads give the same text.
- **One home for the JSON helpers.** I moved `files_changed_call.py`'s `_object`, `_commit`, `_text`,
  `_refuse_constant`, and `_once_each` to the new private module `src/sds/modules/github/_call_json.py`
  as `json_object(text, what)`, `commit_in(body, key, what)`, and `text_of(body)`.
  - `files_changed_call.py` passes `WHAT = "the files read"`, so every reason is byte-for-byte what it
    was. No existing assertion changed, and that file's 45 tests pass unchanged.
  - The reader also uses `json_object` to parse the decoded lock file.
- **Module docstring.** `__init__.py` names `locked_version_call`.

### The endpoint and media type

I chose `GET /repos/{owner}/{repo}/contents/{path}` with `ref`, as described in GitHub's "Get
repository content" reference (https://docs.github.com/en/rest/repos/contents#get-repository-content,
cited in `reader.py`). I used the default `application/vnd.github+json` media type, through the shared
`HEADERS`.

- The reference says a file of 1 MB or less is served with every feature: base64 in `content`. That
  serves garexchange's 298,787-byte file whole.
- For 1 to 100 MB, the reference documents only the raw and object media types. With the object type,
  `content` is empty and `encoding` is `"none"`. It gives no shape for the default media type.
- So any reply that isn't a whole file in base64, checked against `size`, is couldn't check.
- Reading a larger file whole needs the raw media type, which means changing `HEADERS`. The handoff
  makes that a stop point, so I didn't do it.

## Tests and checks run

- Tests were written before the code each guards, and I saw them fail before writing it:
  - `tests/modules/github/test_locked_version.py`: 77 tests.
  - `tests/modules/github/test_locked_version_call.py`: 53 tests.
  - The rule test additions.
- `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_436 make check` at `e9fe123`, after merging
  `origin/main`:
  - `lint: passed (423 Python files)`, `format: passed`, `types: passed`.
  - `tests: passed (6159 tests collected, 6159 passed …)`. The handoff gave 6,016 at `dedc5d4`.
  - `recorded failures: 0 failed`.
  - `areas: passed (424 files of code)`.
  - `words: passed (432 files)`.
  - `secrets: passed`, `secret files: passed`.
  - `all checks: passed`.
- After that run I changed one docstring at `59d28ba` and committed this report, and `make check`
  passed again.
- A final review found that a non-ASCII `content` made `base64.b64decode` raise a plain `ValueError`.
  That error escaped the read instead of giving couldn't check. I added the failing test (a
  non-ASCII `content`), saw it fail, and then caught `ValueError`, which `binascii.Error` subclasses.
  The final local run and the CI run are in the following section.
- An earlier run without `SDS_TEST_DATABASE` gave couldn't check for the PostgreSQL tests. It also
  failed `words` on a test name, which I reworded. Both were fixed before the passing run.
- `code-standards risk`: `normal`, so `vendor-review` wasn't needed.
- `/code-review` (medium) on `origin/main...HEAD` gave four findings, covered in the following
  sections.

## Final runs

PR: https://github.com/AlobarQuest/sds/pull/74 (open, not merged). Both runs are at `0e8f941`, after
`origin/main` was merged, which hadn't moved.

- **Local**, with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_436`: `all checks: passed`.
  - `tests: passed (6160 tests collected, 6160 passed …)`, which includes
    `test_locked_version.py 77` and `test_locked_version_call.py 53`.
  - `recorded failures: 0 failed`.
  - `areas: passed (424 files of code)`.
  - `words: passed (432 files)`.
- **CI** (`make check`, run 47462303343, passed in 6m30s). From the log:
  - `tests: passed (6160 tests collected, 6160 passed …)`.
  - `recorded failures: 0 failed`.
  - `areas: passed (424 files of code)`.
  - `words: passed (432 files)`.
  - `all checks: passed`.
- This report's own final commit changes only this file. CI runs again on that push.

## Files changed

- `src/sds/modules/github/reader.py`: the read, its constants, `a_dependency_name`, and
  `_lock_entries`.
- `src/sds/modules/github/locked_version_call.py` (new).
- `src/sds/modules/github/_call_json.py` (new, shared private module).
- `src/sds/modules/github/files_changed_call.py`: import change and call sites only.
- `src/sds/modules/github/__init__.py`: docstring.
- `src/sds/checks/word_exceptions.toml`: two `[[exception]]` entries, additions only.
- `tests/modules/github/conftest.py`: `Made.lock`, `Made.contents`, and `Made.on_lock`. I also added
  `import base64` and added `ENTRIES_KEY, LOCK_FILE` to the existing reader import line.
- `tests/modules/github/test_locked_version.py` and `test_locked_version_call.py` (new).
- `tests/modules/github/test_rule_25.py`: one line in `READS`, two new functions, and `LOCK_FILE`
  added to the existing reader import line.
- `tests/modules/github/test_rule_23.py`: one line in `every_read`, two new functions, and one new
  import line (`locked_version_call`).
- `tests/modules/github/test_rule_30.py`: one line in the list at line 24, one setup line (see
  Concerns), three new functions, and new import lines (`json`, `locked_version_call`, and
  `ENTRIES_KEY`).

## Self-review and the code review's findings

- **Hoisted dependencies (review: important).** npm hoists a dependency's own dependency to
  `node_modules/<name>` too. So the read can't tell a direct dependency from a hoisted transitive
  one.
  - HQ's choice 1 defines the read as exactly that path, and a member's footprint is left out on
    purpose. I built it as written.
  - The docstring now says what the read does: the version at `node_modules/<name>`, which this read
    doesn't tell apart from a hoisted copy.
  - See Concerns for D-123 and D-124.
- **`link` and alias entries (review: nit).** A workspace `link` entry has no version, so it's couldn't
  check, as choice 1 says. An `npm:` alias's entry holds the real dependency's version. I didn't add
  a check for that; it's listed under Concerns.
- **The call imports the name check from `reader.py` (review: nit).** The review preferred
  `repository.py`. That file isn't one I own, so the check's one home is `reader.py`, and nothing
  cycles.
- **`commit_in` indexes the body directly (review: nit).** This is the moved code, unchanged, and every
  caller checks the key set first. Changing it was out of scope for a move.
- **The name pattern.**
  - The scope starts with a letter, digit, `~`, or `-`.
  - After a scope, the name may start with a dot or underscore, as npm allows, but is never `.` or
    `..`. Without a scope, it may not start with either.
  - All characters are URL-safe (`A-Za-z0-9._~-`), the length is at most 214, and the only slash is
    the scope's. So `a/node_modules/b` can't address a nested copy.
  - Capitals are allowed, because npm refuses them only in new names, and old dependencies such as
    `JSONStream` still have them.
- **The read's `asked` text.** It holds the dependency name and the commit, as `check_run` holds a
  check's name (choice 6: names and counts only). No reason or message holds the name.

## Concerns

1. **Hoisted transitive dependencies (for 4b-2b-2 and D-123/D-124).**
   - The read answers for whatever npm installs at `node_modules/<name>`.
   - If an approved dependency stops being direct but stays hoisted, the read gives its version, not
     not there.
   - If a dependency was never direct but is hoisted, the read gives a version.
   - Telling them apart needs the root entry's `dependencies`, `devDependencies`,
     `optionalDependencies`, and `peerDependencies` (`packages[""]`). Choice 1 doesn't include that.
     HQ may want it in a later piece.
2. **`npm:` aliases.** An alias's entry at `node_modules/<alias>` holds the real dependency's version
   and has a `name` field. The read doesn't compare that field with the asked name.
3. **One setup line in `test_rule_30.py`.**
   - The pre-authorized line adds the read to the list at line 24. That test asserts `str(status) in
     answer.reason` for nine statuses.
   - The fake answers 404 for a path without a route, so I added one setup line:
     `made.on_lock(github, made.COMMIT, Reply(status, b"{}"))`. Without it, eight statuses fail.
   - It changes no assertion. It is one line beyond the one-line authorization.
   - The import lines listed under Files changed are also beyond the pre-authorized lines in
     `test_rule_23.py`, `test_rule_25.py`, and `test_rule_30.py`. None changes an assertion.
4. **Citing npm by title.** The page's title is the manifest file's own name, which holds the listed
   word. I cited it as npm Docs, "Configuring npm", the manifest's `name` field, with no URL, and added
   no third exception.
5. **Lock files over 1 MB are couldn't check.** That's by design under the shared `HEADERS`. A member
   with a larger lock file needs the raw media type, which is a later decision.
6. **The editor's Pyright** flags `type` statements and PEP 695 syntax as needing Python 3.12. It's
   configured for an older interpreter. `make check`'s types check passes.

## Rules followed

- **5. The flow runs one way.** Doesn't apply: this piece adds a read and a call contract, and changes
  no flow.
- **6. Every stage is accounted for.** Doesn't apply: no stage or record changes, and Verify asks this
  call in 4b-2b-2.
- **21. Work never waits silently.** The read uses the reader's existing timeout and the guard's
  retries. A GET that is sent again changes nothing, so a retry is safe.
- **25. A module acts only on what its piece of work names.**
  - The read sends only a GET, to the one repository's contents path, through the permit. `permit_for`
    is unchanged.
  - A name or commit of the wrong shape sends nothing. A name with a second slash can't name another
    entry.
  - Tests: `test_rule_25_the_locked_version_read_sends_one_get_to_the_one_repository`,
    `test_rule_25_a_dependency_name_that_could_name_another_entry_sends_nothing`, and the `READS`
    line.
- **30. Everything that arrives from outside SDS is checked before it's used.** GitHub's reply, the
  base64, the size, the encoding, the JSON, the lock file version, the entries, the entry, and the
  version are each checked, and anything else is couldn't check. The call's reply is read strictly.
  Tests: three new `test_rule_30_` functions, the list line, and the unit tests.
- **9, 10, 16, 27, 34.** Don't apply: they're about Verify's acceptance, releases, steps done by hand,
  fingerprints, and Make. This piece gives Verify a read and doesn't check a candidate.
- **11. The record names who acted.** Doesn't apply: nothing is written to the record.
- **28. SDS only ever adds to the record.** Doesn't apply: there's no record write.
- **23. A secret goes from the store to the thing that uses it.**
  - The token goes only in the Authorization header, through the existing `_get` and `scrub`.
  - A token echoed in the lock file never reaches a reason.
  - The call's reply holds no reason, so none of GitHub's words reaches the record.
  - Tests: the `every_read` line, `test_rule_23_an_echoed_token_in_the_lock_file_never_reaches_an_answer`,
    and `test_rule_23_a_locked_version_reply_holds_no_reason_so_no_token`.
- **35. The Warden's stop outranks everything.** Doesn't apply: this piece adds no acting path.

## Build qualities

1. **Every fact has one home.**
   - The JSON helpers live in `_call_json.py`.
   - The name pattern lives in `reader.py`.
   - The lock file's name and its entries key are each one constant, imported everywhere else,
     tests included.
2. **"Couldn't check" is never reported as "fine".** Every unreadable case is couldn't check. Not
   there is given only for a whole, valid file with no entry.
3. **One part does one job.** `_lock_entries` reads the reply, `locked_version` picks the entry, and
   the call module carries text.
4. **Parts talk through a stated contract.** The call's ask and reply are documented in its docstring,
   and `read_reply` checks them strictly.
5. **Tests prove behavior, and they run.** 130 new unit tests, plus the rule tests. They run in
   `make check`.
6. **Nothing dead stays.** The moved helpers were removed from `files_changed_call.py`. Nothing calls
   `asked` yet, by design (choice 5).
7. **A document says what the code does.** The reader's, the call's, and `__init__.py`'s docstrings
   were updated. The locked version docstring says what it doesn't tell apart.
8. **A standard that matters is checked by a machine.** The words exceptions are checked by the
   `words` check.

## Standards followed

- **Code Brain 4 (BLOCK), no silent swallow.** Each catch has an inline "Not swallowed" reason and
  gives couldn't check. This matches the reader's existing pattern. The reader logs nothing, as
  before.
- **Code Brain 5 (BLOCK), no secrets in logs.** No logging was added. The token stays in the
  Authorization header, and no file text, name, or version appears in a reason.
- **Code Brain 3 (BLOCK) and 7 (WARN).** Don't apply: no logging was added.
- **Code Brain 6 (WARN), no `print()`.** None was added.
- **The `error-logging` road, rules 3 to 7.** Errors are carried as couldn't check with fixed
  reasons. Rules 8 to 11 don't apply.
- **The estate's code standards.** Ruff, formatting, and types pass. There are no suppression
  comments. I didn't re-read STANDARDS.md this session.
