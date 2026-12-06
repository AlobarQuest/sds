Outcome: done

# Report: the outbound guard sends a second secret under a header its caller names (p2-s5, piece e1a)

Worker W-453. Branch `hq/p2-s5-outbound-second-secret`, from `origin/main` at `c888d76`, with
`origin/main` at `71a7fdc` (sds #90) merged before the final push.

## What I built

`Outbound.send` (`src/sds/identity_and_secrets/outbound.py`) takes one more keyword-only parameter,
`header_secret: HeaderSecret | None = None`. `HeaderSecret` is a frozen dataclass declared once in
`outbound.py`: `name: str` and `value: SecretValue`. The value goes out as the whole text of the
header `name` names, with no `Bearer` prefix, which is how `arriving.py` reads
`X-Change-Manager-Credential`.

The changes follow HQ's choices:

1. **The input.** The keyword defaults to none, so no caller or test fake changes. The `send`
   docstring says so in one line: "`header_secret` alone has a default, none, so no caller without
   one changes."
2. **The name is judged before anything is sent.** `_judge_header_secret` runs first in `send`,
   before the permit is asked. It refuses, with `ValueError`, each of the following: something that
   isn't a `HeaderSecret` (`type(...) is`); a name that isn't a `str` matching `HEADER_NAME`; a name
   in `GUARDED_HEADERS` (`authorization`, `host`, `user-agent`, compared in lowercase); and a name
   `headers` also holds in any case. Each refusal names the header's name, never the value.
3. **The value is judged as the credential's is.** It must be `type(...) is SecretValue`, and its
   revealed text must match `HEADER_VALUE`; a refusal doesn't repeat it.
4. **The body check covers both.** `_judge_body` takes the list of held values and refuses a body
   that holds any of them. Its refusal text is "the body holds a secret's value, which goes only in
   its own header", which names no value.
5. **Every refusal text is scrubbed of both.** The second value joins `held`, the list
   `_judged_path` scrubs a permit refusal with.
6. **Either secret may come without the other.** The two are judged and added independently.
7. **No second secret, no change on the wire.** Without the keyword, `send` runs today's code path
   unchanged: the new judging and the new header run only when `header_secret` isn't none.
8. **Retries are unchanged.** The header is built once, before the loop, as the credential's is.
9. **The docstrings say what the code does.** The module docstring now says that a credential goes
   only into the Authorization header and a second secret only into the header its caller names,
   and that a body holding either value is refused. `_headers` and `_judge_body` docstrings were
   updated, and so was the area sentence in `src/sds/identity_and_secrets/__init__.py`.

`_headers` adds the second secret after the credential, so one function builds every header sent.

## Tests and checks

Tests came first. I added only the `HeaderSecret` dataclass, then ran the new tests:
`29 failed, 138 passed`. Every new case failed except the two combinations without a second secret,
which choice 7 says must already pass. All of them failed for one reason: `send` had no
`header_secret` keyword yet, so each call raised `TypeError`. That proves the tests reach the new
keyword, not each behavior separately; each behavior's own assertion passed only once its code
existed. One case I wrote, `header_secret=None` among the wrong kinds, was my mistake (none is the
default, meaning no second secret), and I removed it. Of the 30 cases kept, 28 failed first and 2
passed by design.

New tests in `tests/identity_and_secrets/test_outbound.py` (26 cases):

- `test_each_secret_goes_only_into_its_own_header_with_or_without_the_other`: the four combinations
  of choice 6, each asserting the whole tuple the sender gets (method, URL, the full headers dict
  by equality, body, and timeout), so it also proves choice 7's unchanged wire.
- `test_a_second_secret_under_a_name_the_guard_owns_is_refused`: `Authorization`, `authorization`,
  `HOST`, `host`, and `user-agent`.
- `test_a_second_secret_whose_name_headers_also_hold_is_refused`: lowercase, uppercase, and same
  case clashes with `headers`.
- `test_a_second_secret_under_a_name_of_the_wrong_shape_is_refused`: empty, a space, a CR LF, a
  colon, and names that aren't text.
- `test_a_second_secret_that_isnt_a_secrets_value_is_refused`: text, bytes, and none as the value.
- `test_a_second_secret_of_the_wrong_kind_is_refused`: text, a tuple, and a number given instead of
  a `HeaderSecret`.
- `test_a_get_with_a_second_secret_is_tried_again` and `test_a_post_with_a_second_secret_is_sent_once`.

New rule tests in `tests/identity_and_secrets/test_rule_23.py` (4 cases):

- `test_rule_23_a_second_secret_that_could_add_a_header_is_refused_without_repeating_it`.
- `test_rule_23_a_body_holding_either_secret_is_refused_naming_neither` (the first, then the second).
- `test_rule_23_a_permit_refusal_is_scrubbed_of_both_secrets`.

No existing assertion changed. The only edit to existing test text is `test_outbound.py`'s module
docstring, which now mentions the second secret.

`make check`, run locally with my own test database (`sds_test_hq_w_453`), after the report was
committed and `origin/main` merged:

```
tests: passed (7296 tests collected, 7296 passed: ...)
recorded failures: 0 failed
areas: passed (544 files of code)
words: passed (552 files)
secrets: passed (657 files, and 1209 versions of files and 122 commits)
secret files: passed (3 patterns of secret files)
all checks: passed
```

7,296 is 7,253 at `c888d76`, plus the 30 new cases, plus 13 from sds #90.

CI on PR #91 (AlobarQuest/sds#91), run `47583600619`, job `make check` passed in 9m4s on head
`0102366`. Its log lines:

```
tests: passed (7296 tests collected, 7296 passed: ...)
recorded failures: 0 failed
areas: passed (544 files of code)
words: passed (552 files)
secrets: passed (657 files, and 1211 versions of files and 125 commits)
all checks: passed
```

This commit adds only these lines to the report; its own CI run is on the PR.

## Files changed

- `src/sds/identity_and_secrets/outbound.py`
- `src/sds/identity_and_secrets/__init__.py` (the outbound guard's area sentence only)
- `tests/identity_and_secrets/test_outbound.py` (new tests and the module docstring)
- `tests/identity_and_secrets/test_rule_23.py` (new tests and their imports)
- `docs/superpowers/reports/p2-s5-outbound-second-secret-report.md`

## Self-review

- `/code-review` (medium) found no correctness bug in the new path. It raised four nits:
  - An empty second secret: not possible, since `SecretValue` refuses empty text.
  - A non-text key in `headers` raises `AttributeError`, not `ValueError`, when a second secret is
    given. The same happens today in `_headers` for every call; nothing is sent either way. I left
    it as is.
  - `GUARDED_HEADERS` could also hold framing and other credential headers (`Content-Length`,
    `Transfer-Encoding`, `Cookie`, `Proxy-Authorization`). Choice 2 names exactly three, so I built
    those three; see concerns.
  - Neither secret's value is checked in the query or in other headers' text; see concerns.
- `code-standards risk`: `high-risk` (secrets: the four changed code and test files), so I ran
  `vendor-review` with its directory in a new `/tmp` directory (`/tmp/w453-vendor.Lp7w/review`).
  Seats: Claude and Codex ran; agy: off by configuration. Codex approved with no findings. The
  Claude seat approved with one low finding, kept by the proof gate and labeled `reproduced`: a
  held value in the query isn't refused. A test in the review directory's `repro/` sent a GET with
  the second secret's value also in `query`, and it failed with `DID NOT RAISE Refused`. That's
  the pre-existing gap the handoff leaves out on purpose; it's the first concern in the following
  list. Nothing was dropped. The review approved the change.

## Small choices I made

- The names: the parameter `header_secret`, the dataclass `HeaderSecret` (fields `name` and
  `value`), and the constant `GUARDED_HEADERS` for the three reserved names in lowercase.
- The second secret is sent as the header's whole value, with no `Bearer` prefix, as `arriving.py`
  reads `X-Change-Manager-Credential`.
- The second secret is judged first in `send`, before the permit is asked. The type must be checked
  before its value joins the list `scrub` takes, which refuses anything that isn't a `SecretValue`.
- The body refusal's text changed from "the credential's value" to "a secret's value", since it now
  covers both. No existing test pinned the old text.
- No rule 30 test: the second secret comes from code in this repository, not from outside SDS.
- `test_outbound.py`'s module docstring now mentions the second secret. It isn't an assertion.

## Concerns

- **Follow-up: a held value in the query, path, or another header's text isn't refused.** The
  guard refuses a held value only in the body. This was true of the credential before this change,
  and the handoff leaves it out on purpose. A later piece could refuse a held value found in the
  encoded query or in any header's text, as the body check does.
- **Choice 2's list of reserved names.** It holds the three the handoff names. Headers that frame a
  message (`Content-Length`, `Transfer-Encoding`, `Connection`) or that other tools treat as
  credentials (`Cookie`, `Proxy-Authorization`) are accepted as a second secret's name. Every caller
  is code in this repository, so this is advice for HQ, not a defect I found a path to.
- **Test database.** `make check` needs `SDS_TEST_DATABASE` for `tests/record`; I created and used
  `sds_test_hq_w_453`. None of my tests use it.
- **Standards.** None of the handoff's concerns went uncovered.

## Rules followed

- **1, 2, 7, 8, 31 (Decide).** Don't apply: the guard decides nothing and records no approval.
- **4 (one front door).** Doesn't apply: no work enters here.
- **5 (the flow runs one way).** Doesn't apply: no stage changes.
- **6 (every stage is accounted for).** Doesn't apply: no stage record changes.
- **21 (work never waits silently; a retry is always safe).** Met: retries are unchanged. A GET
  with a second secret is tried again as any GET is; a POST is sent once. Both have tests.
- **25 (a module acts only on what its piece of work names).** Met: the guard still sends only what
  the caller's permit allows, and the second secret goes only to the header its caller names.
- **30 (everything from outside is checked before it's used).** Met as before: the reply is checked
  by `_checked` unchanged. The second secret's name and value are checked before anything is sent,
  though they come from code in this repository, not from outside, so I added no rule 30 test.
- **9, 10, 16, 27, 34, 36 (Verify, Release, Watch and report, Make).** Don't apply: no check,
  candidate, release, or rollback changes.
- **11 (the record names who acted).** Doesn't apply: the guard writes no record.
- **28 (SDS only adds to the record).** Doesn't apply: no record.
- **37 (a model's budget).** Doesn't apply: no model is called.
- **12 (an instance holds only its own client's secrets).** Doesn't apply: no secret is stored.
- **18 (no instance holds the full hosting credential).** Doesn't apply: nothing touches the
  landlord.
- **23 (a secret never appears on a command line, in a log, or in the record).** Met: the second
  secret leaves only through `reveal()` into its header; every refusal names the header, never the
  value; a permit refusal is scrubbed of both values; a body holding either is refused. Three rule
  23 tests prove it.
- **24 (an exposed secret is dealt with at once).** Doesn't apply: nothing detects an exposure.
- **35 (the Warden's stop outranks everything).** Doesn't apply: no lane or act.

## Build qualities

1. **Every fact has one home.** `HeaderSecret` and `GUARDED_HEADERS` are declared once, in
   `outbound.py`; the header-value shape reuses `HEADER_NAME` and `HEADER_VALUE`.
2. **"Couldn't check" is never "fine".** Every malformed second secret is refused; nothing passes
   on doubt.
3. **One part does one job.** `_judge_header_secret` judges, `_judge_body` checks the body, and
   `_headers` builds the headers.
4. **Parts talk through a stated contract.** The keyword's type is a declared dataclass, and the
   guard checks it with `type(...) is`.
5. **Tests prove behavior, and they run.** 30 new cases, each shown failing first, run in
   `make check`.
6. **Nothing dead stays.** `_judge_body`'s single-credential form was replaced, not kept beside the
   new one.
7. **A document says what the code does.** The module, `send`, `_judge_body`, `_headers`, and the
   area sentence were updated to match.
8. **A standard that matters is checked by a machine.** The rule 23 behavior is pinned by tests
   that run in `make check`.

## Standards followed

- **Code Brain 5 (BLOCK): never log or echo secrets.** Met: no refusal holds either value; the
  guard logs nothing.
- **Code Brain 4 (BLOCK): never silently swallow an exception.** Met: no `except` was added.
- **Code Brain 3 (BLOCK): structured JSON logs.** Doesn't apply: no log line was added.
- **Code Brain 8 (WARN): no internals in an answer.** Met: refusals name a header and a reason,
  never an error's text.
- **Lesson 6 (error-logging): a credential goes only in a header, never the URL.** Met for the new
  secret, which goes only into its header. The guard doesn't refuse a value a caller puts in the
  query itself; see concerns.
- **Road `secrets-handling`.** Met: the secret arrives as a `SecretValue` reference and is revealed
  only into the header; test values are made up at run time.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`.** Met: `make check` runs Ruff lint
  and format, the words, areas, and secrets checks, and the tests, and passes.
