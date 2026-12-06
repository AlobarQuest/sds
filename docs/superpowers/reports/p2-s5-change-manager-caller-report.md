Outcome: done

# Report: Change Manager's caller to its instance (p2-s5-change-manager-caller)

Worker W-454, branch `hq/p2-s5-change-manager-caller`, from `origin/main` at `cb42530` (e1a, sds
#91, merged). PR: #92.

## What I built

- **One home for the wire's names** (choice 1). `src/sds/instance/web/wire.py` holds the
  credential header, `BEARER`, the three paths, both field sets, the fingerprint prefix,
  `STATUSES`, `CREDENTIAL_REFUSED` (403), the two answer choices (`APPROVE`, `REFUSE`), and every
  key of an answer's reply and of the read's reply. It imports only `types`, `typing`, and
  `sds.intake.answers`. `arriving.py`, `client_paths.py`, and `record_reply.py` import these names
  in place of their own definitions and literals, so each name is still importable from its old
  module. No behavior changed, and no existing test changed.
- **The caller** (`src/sds/change_manager/caller.py`) and its reply reader
  (`src/sds/change_manager/reading.py`):
  - `Caller(host, outbound, credential, *, timeout=10.0)` takes the instance's address, a built
    `Outbound`, and Change Manager's credential as inputs. It reads no setting and no environment.
  - `permit_for(host)` allows `GET /record` and `POST /answers` at that host and nothing else.
  - `read(token)` sends a `GET` with the login token as the guard's credential and Change Manager's
    credential as `HeaderSecret(name=CREDENTIAL_HEADER, ...)`. A 200 body is checked against its
    closed form at every level, and each version's fingerprint is recomputed as
    `FINGERPRINT_PREFIX + sha256(encoding_of(content))`. It gives back a `ReadAnswer` of frozen
    `Work`, `Place`, `Version`, and `UnreadWork` values, which the caller declares.
  - `answer(token, version, choice, reason=None)` sends one `POST` whose body has exactly
    `ANSWER_FIELDS`, built from the version the read gave. The fingerprint comes from that
    version's held encoding, so no typed fingerprint can stand in for it. It gives back an
    `IntakeAnswer`.
  - Every reply is one of three answers, as choice 8 lists. A 403 is couldn't check, naming Change
    Manager's credential. The guard's `Refused`, `NoAnswer`, or `ValueError` is couldn't check,
    named by type and scrubbed of both secrets. A body that isn't JSON, or one nested too deep, is
    also couldn't check. So is a read's reply whose bytes hold either secret, before it's read, so
    no work the caller gives back holds one. A form reason, which can name a work, is scrubbed of
    both secrets.
  - It logs one `structlog` line per call: the path, the status, the answer's `taken`, and the
    refusal's member name. It never logs a secret, a body, or a reason.
- The area's statement (`src/sds/change_manager/__init__.py`) says what the caller takes in and
  gives out. Its old sentence said that what Change Manager gives out when a client doesn't accept
  was "not settled". D-132 has since settled it, so the statement now says the client may decline
  to accept, with a reason. The old statement also said an acceptance goes through the answers
  path. The model's Change Manager section doesn't say which path it uses, so I dropped that
  clause; the statement names the answers path only for an answer to a proposal version.

## Small choices I made

- **`Version` holds its content's encoding,** not the content or a fingerprint. `content` and
  `fingerprint` are properties derived from it each time, as `proposal_version.py` derives its
  own. `content` returns a new dict, so changing it changes nothing held.
- **Entries are checked only as JSON objects** and frozen, with each object read-only and each list
  a tuple. Their columns are `sds.record.rows`', which the caller can't import. A version's content
  is checked by `encoding_of` (exactly its parts) and by the fingerprint.
- **The answer's choices are two names in `wire.py`,** which `test_wire.py` pins to
  `sds.orchestrator.entries.Answer`'s values. The caller can't import the orchestrator. See the
  concerns.
- `reason=None` is sent as JSON `null`, so the body's keys always equal `ANSWER_FIELDS`. The path
  treats `null` as a missing reason.
- A read answers with Intake's `Taken` and `Refusal` in its own `ReadAnswer`, and an answer
  returns Intake's `IntakeAnswer`. Neither is the instance's own type.
- The contract test uses an in-memory record that lists its works (`ListsItsWorks` in
  `tests/change_manager/conftest.py`), so it needs no database. It imports helpers from
  `tests/instance/conftest.py`, `tests/instance/web/conftest.py`, `tests/decide/conftest.py`,
  `tests/orchestrator/conftest.py`, and `tests/record/reading/conftest.py`. It moves nothing out
  of them.
- The second work in the contract test proposes `VERSION_WITH_A_DEPENDENCY` with its kind set to
  None, since a model's version holds no kind. Its dependency part and `VERSION`'s non-ASCII text
  are the parts where a JSON round trip could change the content.

## Tests and checks

Each test was shown failing before its code. `test_wire.py` failed at collection (no `wire`
module), and every `tests/change_manager` file failed at collection (no `sds.change_manager.caller`).
Three later fixes were each shown failing with the fix taken out, then passing: the 400 whose
`refusal` isn't text (`1 failed, 58 passed` without the fix), a read nested too deep
(`1 failed, 1 passed` without it), and a read's reply that holds a secret (`4 failed` without
it).

`make check` on this branch, locally, with `SDS_TEST_DATABASE` naming my database
`sds_test_hq_w_454`:

```
lint: passed (556 Python files)
format: passed (556 Python files)
types: passed (556 Python files)
tests: passed (7459 tests collected, 7459 passed ...)
recorded failures: 0 failed
areas: passed (557 files of code)
words: passed (565 files)
secrets: passed (671 files, and 1234 versions of files and 125 commits)
secret files: passed (3 patterns of secret files)
all checks: passed
```

The run collected 7,459 tests, up from 7,296 at `cb42530`. The new tests are 157 in
`tests/change_manager` and 6 in `tests/instance/web/test_wire.py`.

**The fingerprint round trip on a real reply.** `test_the_real_instance.py` runs two works to
Decide on the record and reads them through the real `web_application`, using FastAPI's test client
as the guard's sender. The first work holds `VERSION`, with non-ASCII text, an emoji, a backslash,
and a newline. The second holds a version with a dependency. In both, the fingerprint the caller
recomputes from the content that came over the wire equals `proposal_version.fingerprint` of the
stored version:

- `sha256:560febbfedf33115a2b1f3f4f4221097d4e0d17eb72bc01408bd98f0e6aa765b` (`VERSION`)
- `sha256:1cd769de709eeed7968825c6205ad5856cd40f1ba078479c0c7a8168d8c5fa07` (with a dependency)

The content also comes back equal to `content()`. The caller then approves the first work, and the
record holds an `Answered` by `WHO_ANSWERED` (the login's person), number 1, approve, with that
fingerprint. It refuses the second with the reason "Not this month, é.", and the record holds that
refusal and reason with the second fingerprint. All four contract tests pass.

**Reviews.**

- `code-standards risk --repo .` gave the verdict `normal`, so `vendor-review` wasn't needed and
  didn't run.
- `/code-review` (medium) on `origin/main...HEAD` found three minor issues, and I fixed all three:
  - A `RecursionError` from freezing a deeply nested entry escaped `read`. It's now couldn't
    check, and a test covers it.
  - A token that isn't a `SecretValue` reached the guard and could raise outside the three
    answers. It's now refused with a `ValueError` before anything is sent, and a test covers it.
  - An unreachable check that the body's keys equal `ANSWER_FIELDS` was removed (build quality 6).
    `test_answering.py` asserts the sent body's keys against the constant.

## Files changed

- New: `src/sds/instance/web/wire.py`, `src/sds/change_manager/caller.py`, and
  `src/sds/change_manager/reading.py`.
- Changed: `src/sds/change_manager/__init__.py` (the area's statement), and
  `src/sds/instance/web/arriving.py`, `client_paths.py`, and `record_reply.py` (the move only).
- New tests: `tests/change_manager/conftest.py`, `test_answering.py`, `test_light_import.py`,
  `test_reading.py`, `test_replies.py`, `test_rule_23.py`, `test_rule_25.py`, `test_rule_30.py`,
  and `test_the_real_instance.py`, plus `tests/instance/web/test_wire.py`.
- This report.

Nothing else changed: not `outbound.py`, `https_sender.py`, the record, Decide, the orchestrator,
`pyproject.toml`, `uv.lock`, `README.md`, `CLAUDE.md`, the workflow, the `Makefile`,
`word_exceptions.toml`, `recorded_failures.toml`, or `PROJECT.md`. The change adds no dependency.

## Self-review

- The move changes no bytes on the wire. Every existing web test passes unchanged, including the
  read route's and the answer path's exact-body assertions.
- `test_light_import.py` imports the caller in a fresh interpreter and finds no `fastapi`,
  `starlette`, `sds.record`, `sds.orchestrator`, or `sds.decide` in `sys.modules`.
  `test_wire.py` finds that `wire.py` pulls in nothing outside the standard library and
  `sds.intake.answers`.
- The secrets appear only in the two headers. Tests check the URL, the other headers, and the
  body. Every log line, reason, `repr`, and value given back is searched for both secrets, under
  every reply kind, with a reason that holds a secret, with a sender error whose text holds both,
  and with a read reply whose work name or entry holds one. A positive control shows the log
  search reads the caller's own line (`change manager call`, the path, and the status), and the
  same test checks that the answer's reason text isn't logged.
- A `POST` is sent once on no reply and on a gateway error. A `GET` may be sent up to three times
  on a gateway error, which is the guard's behavior.

## Concerns

- **The answer's choices have two homes.** `wire.APPROVE` and `wire.REFUSE` equal
  `sds.orchestrator.entries.Answer`'s values. The caller can't import the orchestrator, and
  `entries.py` was outside this piece's files, so it can't import `wire.py`. `test_wire.py` checks
  that they're equal, which keeps them in step but is still two homes (build quality 1). A later
  piece could define `Answer`'s values from `wire.py`.
- **Two literals stay in the paths.** The `"Authorization"` header name in `arriving.py` and the
  `"Cache-Control"` header in `client_paths.py` stay literals: they're HTTP's names, not this
  wire's. `wardens_paths.py`'s `/closes` and its fields weren't in this piece's files, so they stay
  where they are.
- **The test conftest's credential header.** `tests/instance/web/client_paths/conftest.py` keeps
  its own `CREDENTIAL_HEADER` literal. It's an existing test file, which I didn't touch. Its tests
  pin the wire's bytes, so it's arguably right as an independent copy.
- **Scratch copies.** While showing two fixes failing, I copied `caller.py` once to
  `/tmp/w454-caller.py` and once to `/tmp/w454-c.py`, straight into `/tmp` rather than into a new
  `/tmp` directory as the handoff asks. Both were restored and deleted at once. A third copy went
  inside the worktree and was moved back.
- **No standard covers checking a reply's closed form,** except rule 30. I followed
  `landlord.py`'s parser: refuse a repeated key or a NaN constant, and treat an exact key set as
  the form.

## Rules followed

- **1** (no change without a decision): the caller only sends the person's explicit answer to the
  record's one path; it decides nothing.
- **2** (SDS acts alone only where something covers it): the caller never acts on its own; each call
  is a person's read or answer.
- **7** (only the client approves): the answer goes with the person's login token, and the instance
  names who answered from it; the contract test shows the record holds it as that login's.
- **8** (house rules): not touched; the caller sets no rule.
- **31** (an approval is proven, tied to identity and fingerprint): the fingerprint sent is the one
  computed from the version's content as read, never typed; the contract test shows the stored
  `Answered` names the login's person and that fingerprint.
- **5** (the flow runs one way): the caller adds an answer only through the instance's path, which
  enforces the flow.
- **6** (every stage accounted for): not affected; the caller adds no stage line.
- **21** (no silent waits; retries safe): a `POST` is sent once and with no reply is couldn't check
  (the page says it wasn't recorded); a `GET` is retried only by the guard, which changes nothing.
- **25** (a module acts only on what its work names): the permit allows exactly `GET /record` and
  `POST /answers` at the instance's address; `test_rule_25.py` shows `/requests`, `/closes`, other
  methods, other paths, and other hosts refused before anything is sent.
- **30** (everything from outside is checked): the read's reply is checked against its closed form
  at every level, each fingerprint against its content, and an answer's reply against its exact
  body; anything else is couldn't check (`test_rule_30.py`, `test_replies.py`).
- **9** (a breaking change never rolled out): doesn't apply; nothing is rolled out.
- **36** (a rolled-back change is held): doesn't apply.
- **11** (the record names who acted): the instance names the person from the token; the caller
  never names who acted itself.
- **28** (only adds to the record): the caller only reads and adds an answer through the path.
- **12** (an instance holds only its client's secrets): the caller holds Change Manager's one
  credential, good only at its own instance, and the person's token for the call.
- **19** (a member's app can't reach its instance): doesn't apply; Change Manager isn't a member's
  app.
- **23** (a secret goes from the store to its user only): each secret goes only into its own
  header; neither is logged, in a body, the URL, a reason, a `repr`, or a value given out
  (`test_rule_23.py`).
- **24** (an exposed secret is dealt with): doesn't apply; nothing here detects exposure.
- **26** (each part has only the access it needs): the caller's permit reaches two paths, and it
  imports none of the instance's record, Decide, or orchestrator (`test_light_import.py`).
- **14** (instances differ only in settings and secrets): the caller is the same for every
  instance; the address and credential are inputs.
- **15** (one repeatable creation process): doesn't apply.
- **33** (everything pinned): no dependency added.
- **35** (the Warden's stop): doesn't apply; the caller takes no act the stop governs, and the
  instance's paths keep their own checks.

## Build qualities

1. **One home:** the wire's names moved to `wire.py`, and both sides import them; the remaining
   second home (the answer choices) is under concerns, held equal by a test.
2. **Couldn't check is never fine:** every reply maps to stored, refused (named), or couldn't
   check; a 403 is couldn't check, never refused.
3. **One part, one job:** `wire.py` names, `reading.py` checks and builds the read's values,
   `caller.py` sends and maps replies.
4. **A stated contract, checked:** `test_the_real_instance.py` runs the caller against the real
   web application; `test_wire.py` checks that the routes use the wire's names.
5. **Tests prove behavior and run:** 163 new tests, all collected and passing in `make check`.
6. **Nothing dead:** the unreachable field-set branch was removed after review.
7. **Documents say what the code does:** each module's docstring states its contract; the area's
   statement was updated for the caller and D-132.
8. **A checked standard:** no new standard; the existing checks all pass.

## Standards followed

- **Code Brain 5 (never log secrets or bodies):** the one log line names path, status, taken, and
  the refusal member; tests search every log for both secrets.
- **Code Brain 4 (never swallow an exception):** each caught error becomes couldn't check named by
  its type, with a comment that says so; programming misuse (wrong token, version, choice, or
  reason type) raises `ValueError` before anything is sent.
- **Code Brain 3 (structured logs through structlog):** the area logs through
  `structlog.get_logger(__name__)`, as the instance does.
- **Code Brain 8 (no internals in an answer):** reasons name an error's type or a place in the
  form, never an error's text or a value that arrived.
- **Code Brain 7 (bound fields):** the log line uses keyword fields.
- **Lesson 6 (no credential in a URL):** both secrets go only in headers; a test checks the URL.
- **Road `secrets-handling`:** no secret in a file, log, or command line; every test secret is made
  at run time.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** ruff, pyright, and pytest pass in
  `make check`; no suppression comment was added.

## PR

PR: https://github.com/AlobarQuest/sds/pull/92 (open; not merged).

CI, run 47590757837 on `977b67f`, the commit before this section was written, passed. Its
`make check` lines, from the log:

```
lint: passed (556 Python files)
format: passed (556 Python files)
types: passed (556 Python files)
tests: passed (7459 tests collected, 7459 passed ...)
recorded failures: 0 failed
areas: passed (557 files of code)
words: passed (565 files)
secrets: passed (671 files, and 1235 versions of files and 127 commits)
secret files: passed (3 patterns of secret files)
all checks: passed
```

The commit that adds this section starts one more run, and it changes only this report.
