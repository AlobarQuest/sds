Outcome: done

# Report: p2-s4-alert-sender

Worker W-375, branch `hq/p2-s4-alert-sender`. HQ answered the stop point on notices: option 1, alerts
only (`p2-s4-alert-sender-question-answered.md`).

## What I built

- **The outbound guard sends a body** (point 3). `Outbound.send` takes `body: bytes | None`, a required
  keyword like the others, and the `Sender` protocol takes `body` between the headers and the timeout.
  `https_sender` passes it to urllib as the request's data. Before anything is sent, the guard refuses a
  body that isn't bytes or none (`ValueError`), and refuses a body that holds the credential's value
  (`Refused`, naming no value). Retries are unchanged: only a GET is ever tried again. The GitHub reader
  passes `body=None`, and its rule 25 test now also proves it sends no body.
- **The alert sender** (`src/sds/modules/alert_hub/`):
  - `alert.py`: `Alert` (key, severity, status, title, message, and kind, which defaults to `alert`) and
    `body_of`, which checks an alert and gives the JSON body alert-hub's ingest accepts. It refuses a
    field that isn't text, a kind, key, title, or message holding a secret's shape (`kinds_in`, with the
    reason through `redacted()`) or the token's value, a notice (by name), a key outside alert-hub's
    grammar or holding a time or a counter, a severity or status outside alert-hub's sets, a title with
    space around it (JavaScript's trim set) or outside 1 to 200 characters, a message past 4000
    characters (both counted in UTF-16, as JavaScript counts), and a body past 16384 bytes, measured as
    sent (ASCII-escaped JSON).
  - `answers.py`: `Send` (sent, refused, couldn't send) and `SendAnswer`. Sent gives alert-hub's
    outcome, and the alert's id where alert-hub gives one; refused and couldn't send give a reason.
    Neither can be read as true or false.
  - `replies.py`: `answer_from` checks alert-hub's reply against the replies its source gives. A 202
    `accepted` reply needs an outcome that fits the status sent and a UUID id (null only for
    `resolve_ignored`). A 202 `dropped`/`budget` reply for an info alert, a 400 `invalid` reply with
    text details, and a 413 `too_large` reply are refused. Everything else is couldn't send: 401, 403,
    429, 5xx, any other status, a body that isn't JSON or nests too deep to read, or a body of another
    shape. alert-hub's details reach a reason scrubbed of the token and redacted whole, then cut short
    (at most 5 details of 200 characters each).
  - `sender.py`: `AlertSender(host, token, outbound, timeout=...)`, with one public method, `send`. The
    host is checked with the guard's `HOST` shape when the sender is built. The permit allows exactly
    `POST`, that host, and `/v1/alerts`. The guard's `Refused` or `ValueError` gives refused, and its
    `NoAnswer` gives couldn't send. Every reason is scrubbed of the token, and `repr` names only the host.
    The docstring holds the retry contract (point 6) and the closed-by-hand edge.
- **The Modules statement** (`src/sds/modules/__init__.py`) says what the alert sender takes in and gives
  out.

### What alert-hub's source shows (at `35daeb4`)

- **Request:** `POST /v1/alerts` (`src/ingest/routes.ts:31`). The token goes in the `Authorization`
  header. A query `token` is accepted only on routes that opt in (`src/ingest/pipeline.ts:119-135`), and
  this sender never uses it.
- **Fields and limits:** `src/ingest/validate.ts:3-13`, `82-117`. A notice can't be sent as resolved
  (`validate.ts:98-99`: "a notice is never resolved"), but the sender sends no notice at all.
- **Replies:** `pipeline.ts:145-153` (401, 413), `183` (429), `195` (202 dropped), `218` (400),
  `237` and `243` (202 accepted), and `27` and `41-50` (500). `routes.ts:22` gives a 400 for a body that
  isn't JSON.
- **A repeated send (point 6):** a firing alert sent again while it's open is the same alert:
  `recordRepeat` adds to `repeat_count` and notifies no one (`src/engine/lifecycle.ts:92-98`, `178-179`).
  A concurrent pair resolves the same way (`180-188`). A resolved alert sent again finds no open alert and
  gives `resolve_ignored` (`197-198`, `206`). The edge: if a person closed the alert by hand between the
  two sends, or it was resolved before the collapse window, the second send opens a new alert that
  notifies (`119`, `135-169`). HQ ruled that acceptable under rule 21, since it reports a condition that
  still holds. It's named in `sender.py`'s docstring.
- **A notice sent again** is a second row and a second delivery (`lifecycle.ts:222-254`,
  `pipeline.ts:234-239`), so the sender refuses a notice by name.

### Ported from version 1 (orchestrator `6d63d245`, ORC-272)

From `src/alert_hub_client/__init__.py` and `tests/alert_hub_client/test_client.py`:

- **Ported:** the key grammar, checked before any send (`KEY_GRAMMAR`,
  `test_a_key_outside_the_grammar_is_refused_before_any_send`); the token kept out of every error
  (`test_the_token_never_appears_in_an_error`); `fire_once`'s single request with no retry, its
  never-raising answer, and its refusals after one request
  (`test_fire_once_refusals_return_false_after_one_request`,
  `test_fire_once_transport_failure_returns_false_after_one_request`); and the `MAX_MESSAGE` limit
  counted in UTF-16.
- **Changed:** version 1 cuts a long message to the limit. This sender refuses it, as point 2 says.
  Version 1 reads any non-202 as "not accepted" and a 202 as accepted without checking its body. This
  sender checks the body, and splits refused from couldn't send.
- **Not ported:** the open-key state file and first-sighting clocks (left out by the handoff; finding
  ORCH-046 stays open there), the 429 wait and retry (a retry is the caller's choice here), and
  `alert_key` and the dependency-bump key builders (the key naming scheme is left out).

### Detail rule 52 (ADR-0021; OA-99 to OA-102)

- **OA-102** (the orchestrator sends its own alert on an unhandled exception, only `POST /v1/alerts`, no
  exception text): its sending half is kept, as tests. The sender only POSTs to `/v1/alerts`
  (`test_rule_25_every_request_is_a_post_to_the_one_path_on_the_one_host`, and the permit's refusals),
  and a reason names an error's type only
  (`test_rule_23_a_sender_error_that_holds_the_token_gives_only_its_type`). Raising the alert on a fault
  belongs to the instance's fault alarm (ORC-057), a later piece.
- **The two-ledger split and OA-99 to OA-101** (outcome alarms and liveness): they belong to the later
  pieces that raise alerts (ORC-057, ORC-059, ORC-096) and to Watch and report. Nothing here holds them.

## Tests and checks run

The code is final at `f635abf`. Later commits change only this report. `origin/main` was still
`e150a4b` at the last fetch, so the merge was a no-op.

- **`make check` on `f635abf`, locally:** `all checks: passed`. Lint, format, types, tests (2,653
  collected), recorded failures, areas, `words` (193 files), and `secrets` (218 files, 304 versions of
  files, and 22 commits) each passed. The one test that didn't pass is the listed recorded failure
  `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert` (step 4,
  the orchestrator). It ran with `SDS_TEST_DATABASE` naming my local test database `sds_test_hq_w_375`.
- **CI:** the `make check` job on `f635abf` (run 46624589751) passed: `all checks: passed`, with 2,653
  tests collected and 2,652 passed (the one is the recorded failure). The run on `fe006bb` (run
  46622823886) also passed, with 2,642 collected.
- **Collected tests:** 2,511 at `e150a4b` (CI run 46614289260) and 2,653 at `f635abf` (142 more): 133 in
  `tests/modules/alert_hub/` (`test_answers.py` 10, `test_rule_21.py` 5, `test_rule_23.py` 30,
  `test_rule_25.py` 20, `test_rule_30.py` 68), 7 more in `test_outbound.py`
  (77 to 84), and 2 more in `test_https_sender.py` (17 to 19).
- **Time.** The tests check doesn't print its own time, and it's most of `make check`'s, so I compared
  whole runs:

  | Run | Commit | Time | Tests collected |
  |---|---|---|---|
  | CI, `main` (run 46614289260) | `e150a4b` | 10 min 41 s | 2,511 |
  | CI, this PR | `fe006bb` (code as at `bd3748b`) | 9 min 45 s | 2,642 |
  | CI, this PR | `f635abf` | 7 min 11 s | 2,653 |
  | Local, a clone of `e150a4b` | `e150a4b` | 5 min 47 s | 2,511 |
  | Local, this branch | `bd3748b` | 5 min 51 s | 2,642 |
  | Local, this branch | `f635abf` | 6 min 2 s | 2,653 |

  CI times are each run's start to its last update. The new tests take well under a second (`tests/modules/alert_hub` runs in 0.05 s). The differences
  between runs are noise. The tests check's limit is 1,200 seconds.
- **Mutations**, each in its own copy under `/tmp/w375-mut-<n>` of `acb1eab`, running
  `tests/modules` and `tests/identity_and_secrets` (526 tests; the control copy passed all 526):

  | Mutation | Result |
  |---|---|
  | 1. A 5xx gives sent | 6 failed, including `test_rule_30_a_reply_alert_hub_doesnt_give_is_couldnt_send` (500, 502, 503, 504) and `test_rule_21_a_send_that_couldnt_send_is_never_tried_again_by_the_sender` |
  | 2. The title isn't screened | 7 failed: `test_rule_23_an_alert_holding_a_secrets_shape_is_refused_and_sends_nothing`, every shape in a title |
  | 3. The token goes into the body | 8 or more failed, including `test_rule_23_the_token_goes_only_in_the_authorization_header` (the guard refuses the body, so nothing is sent) |
  | 4. The permit allows any path | 6 failed: `test_rule_25_another_method_host_or_path_is_refused_and_sends_nothing` (5 paths) and `test_rule_25_a_path_that_resolves_elsewhere_is_refused` |
  | 5. A POST is tried again | 8 or more failed, including `test_rule_21_a_send_that_couldnt_send_is_never_tried_again_by_the_sender` and `test_only_a_get_is_ever_tried_again[POST]` |
  | 6. The guard lets a body holding the credential through | 5 failed, including `test_rule_23_a_body_holding_the_token_is_refused_by_the_guard` |

- **`code-standards risk`:** high-risk (rule `secrets`, on `outbound.py`, `https_sender.py`, and their
  tests), so I ran `vendor-review` as well as `/code-review`.
- **`vendor-review`** (`/tmp/vendor-review-6py_i9fk`), on the tree at `acb1eab`: Claude and Codex ran
  and finished; agy is off by configuration. The high-risk files (`src/sds/identity_and_secrets/`) haven't
  changed since `acb1eab`, so I didn't run it again. No finding was dropped. Codex's one finding (medium, `replies.py:93-94`, cited): alert-hub's
  details were cut to 200 characters before the token was scrubbed, so a token echoed across the cut
  left a fragment in the reason. **Reproduced**: with a detail of 190 characters and then the token, the
  reason held the token's first 10 characters (`assert 'made-up-al' not in '...xxmade-up-al'`). Fixed in
  `bd3748b`: each detail is scrubbed and redacted whole, then cut. The repro is
  `test_rule_23_a_token_alert_hub_echoes_across_the_cut_leaves_no_part_of_it`. To use the test
  fixtures, I ran the repro once from a temporary file in `tests/modules/alert_hub/`, then deleted it
  before any commit; the skill says to keep repros out of the repo.
- **`/code-review` (medium)**, on the tree at `acb1eab`, five findings:
  - **Empty credential** (marked important): not reachable. `SecretValue` refuses empty text.
  - **Title trimmed with Python's set, not JavaScript's** (nit): fixed. `TRIMMED` holds JavaScript's
    `trim()` set, with two tests.
  - **`kind` not screened** (nit): fixed. `kind` is screened with the other text fields.
  - **A `resolve_ignored` reply with no `id` key** (nit): no change. alert-hub's reply sets
    `id: out.alertId`, and `alertId` is `null` there (`lifecycle.ts:198`), which `JSON.stringify` keeps.
  - **The guard allows a GET with a body** (nit): no change. The permit decides the method. The alert
    sender's permit allows only POST, and the GitHub reader sends no body. This is a concern for a future
    caller.
- **`/code-review` (low), on `acb1eab..f635abf`** (the fixes, the citation corrections, and the new
  tests): no findings.
- **Citations:** I re-read `validate.ts` and `routes.ts` with line numbers and corrected three cites in
  `f635abf`: the key check is at line 90, the route at line 31, and "a notice is never resolved" at
  lines 98-99.
- **Tests added after the reviews** (`f635abf`): a token a header can't hold gives refused, nothing
  sent, and no token in the reason (the guard's `ValueError` path in `sender.py`); and `Send` and
  `SendAnswer` can't be read as true or false, and refuse an answer of the wrong shape
  (`test_answers.py`).

## Files changed

- `src/sds/identity_and_secrets/outbound.py`, `src/sds/identity_and_secrets/https_sender.py`
- `src/sds/modules/__init__.py`, `src/sds/modules/github/reader.py`
- `src/sds/modules/alert_hub/__init__.py`, `alert.py`, `answers.py`, `replies.py`, `sender.py` (new)
- `tests/identity_and_secrets/test_outbound.py`, `tests/identity_and_secrets/test_https_sender.py`
- `tests/modules/github/conftest.py`, `tests/modules/github/test_rule_25.py`
- `tests/modules/alert_hub/conftest.py`, `test_answers.py`, `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`,
  `test_rule_30.py` (new)
- This report.

`tests/modules/github/test_rule_23.py` needed no change: it drives the real opener, below the
`Sender` protocol.

## Self-review

- Every send gives one of three answers, and the module raises nothing for alert-hub being down. Each
  `except` says why it isn't a swallow.
- No reason repeats a caller's field. A reason names the field and what's wrong with it, so a secret in
  a field can't reach a reason. alert-hub's own text is scrubbed and redacted before it's cut.
- Small choices the model leaves open:
  - **"No time or counter" in a key:** a key can't tell a counter from a name's own number by shape.
    The check refuses a run of four digits or more (a year, a date, an epoch, a large count) and a
    clock time (`digit:digit`). A short number is accepted. This also refuses a key holding a commit SHA
    or a long id; the key naming scheme, a later piece, can widen or narrow it.
  - **A message is always sent,** possibly empty; alert-hub allows it to be absent.
  - **`kind` is sent as `alert`** explicitly, though alert-hub treats a missing kind as an alert.
  - **A 202 `dropped` reply is refused** (alert-hub chose not to keep it), and only for an info alert,
    since the source drops nothing else. A dropped reply for another severity is couldn't send.
  - **The body is ASCII-escaped JSON,** so every non-ASCII character counts as six bytes or more
    against alert-hub's 16384-byte limit. A long non-ASCII message that alert-hub would take as UTF-8
    is refused here: 3,000 `é` characters are refused, though they're within 4000 characters. The
    escaping avoids encoding a lone surrogate, which UTF-8 can't hold, and the size checked is the size
    sent.
  - **A 413 is refused,** though the sender checks the body's size first, so it can only come from a
    disagreement about size.
  - **The answer holds no key,** so a refused key never travels in an answer. The caller knows the key.
  - **The send's answer type is its own** (`Send`), not `sds.checks.result.Answer`. Passed and failed
    don't fit a send: alert-hub refusing an alert isn't a failed check. The GitHub reader made the same
    call for its reads.
  - **The `User-Agent` is `sds-alert-sender/1`.**

## Concerns

- **The handoff says the guard refuses a body holding the credential "as it does for the path".** The
  guard never refused a path holding the credential. It keeps the value out of a refusal's text, and
  the permit judges the path. I added the body check only, as point 3 asks. A path check would be a
  one-line addition if HQ wants parity.
- **The guard doesn't tie a body to a method** (the code review's GET-with-a-body nit). Every permit so
  far decides the method, so nothing is exposed today.
- **Python's `json.loads` and JavaScript's `JSON.parse` differ at the edges** (duplicate keys, very
  large numbers). The sender reads only alert-hub's `status`, `id`, `outcome`, `reason`, `error`, and
  `details`, all strings or a list of strings, so this doesn't change an answer.
- **A baseline copy without `.git` can't run the tests check:** `tests/checks/test_make_check.py` needs
  git. My first baseline (a `git archive` copy) failed for that reason, so I timed a `git clone` instead.
- **Leftover throwaway paths:** `/tmp/w375-base` (the `git archive` copy), `/tmp/w375-base2`, `/tmp/w375-mut-m0` to `m6`, `/tmp/w375-mutate.sh`, the
  check logs `/tmp/w375-*-check.txt`, and `/tmp/vendor-review-6py_i9fk`. The permission hook denied
  `rm -rf`, so they're still there; all are mine. The local database `sds_test_hq_w_375` is also mine.
- **The untracked file `docs/superpowers/reports/p2-s4-alert-sender-question-answered.md`** is HQ's
  copy of my question with its answer. I left it uncommitted.

## Left open

- **Notices.** They wait for a piece that can make a repeated notice harmless: a notice id at alert-hub,
  or a record entry read before a retry.
- **Version 1's open-key state file and first-sighting clocks**, with finding ORCH-046 (an unreadable
  state file read as empty), which stays open.
- **The address as a setting, the key naming scheme, who receives an alert, how severities are chosen,
  and where the token comes from** (the store's Bitwarden adapter): all left out by the handoff.
- **The parts that raise alerts:** the instance's fault alarm (ORC-057), the stuck-work and failed-work
  alarms (ORC-059, ORC-096), and the conveyor's stops.

## Rules followed

Each rule test was written before its code. A test of rule 23 also guards the outbound guard's change
(point 3).

- **Rule 21 (work never waits silently; a retry is safe):** `test_rule_21.py` proves the same alert
  sends the same request, with alert-hub's `repeat` read as sent, and that the sender never sends twice
  itself (a 502, a 503, or a timeout gives couldn't send after one request, with no wait). It also proves
  the alert's body holds no time or counter, and `test_rule_30.py` refuses a key that holds one. The
  contract in `sender.py` cites alert-hub's source for a harmless repeat. **Left for later:** raising
  work past its limit as an alert belongs to the orchestrator and Watch and report (ORC-059, ORC-096).
  The recorded failure `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`
  (step 4, the orchestrator) isn't touched here.
- **Rule 23 (a secret goes from the store to the thing that uses it):** `test_rule_23.py` proves the token
  goes only in the `Authorization` header (never the URL, the body, another header, a `repr`, or a
  reason); a kind, key, title, or message with any secret's shape, or the token's value, is refused with
  nothing sent; the guard refuses a body holding the token; an echoed token, whole or across the cut,
  never reaches an answer; and a sender error gives only its type. **Left for later:** where the token
  comes from (the store's Bitwarden adapter, Identity and secrets).
- **Rule 25 (a module acts only on what its piece of work names):** `test_rule_25.py` proves the sender
  has one method, `send`; every request is a POST to `/v1/alerts` on the given host; another method,
  host, or path (dot segments included) is refused and sends nothing; and a host of the wrong shape is
  refused when the sender is built. Nothing here deletes.
- **Rule 30 (everything from outside is checked before it's used):** `test_rule_30.py` proves a field
  outside alert-hub's sets or limits is refused before sending, a notice is refused by name, lengths are
  counted and titles trimmed as alert-hub does, and a body past 16384 bytes is refused. On the reply
  side, alert-hub's shapes give sent or refused, and anything else (5xx, 401, 403, 429, a timeout, a
  redirect, not JSON, or the wrong shape) gives couldn't send.
- **Rule 5, 6, 9, 10, 11, 16, 27, 28, 34, 35, 36, 37, 12, 18:** don't apply to this piece. It has no
  stage, writes nothing to the record, rolls out nothing, holds no hosting credential, and runs no
  model. Rule 11 (the record names who acted) applies when a later piece writes a send to the record.
  Rule 35 (the Warden's stop) applies to the callers that decide to send.

### Build qualities

1. **One home:** alert-hub's sets and limits live in `alert.py`, its replies in `replies.py`, and the
   host's shape is the guard's `HOST`.
2. **Couldn't send is never sent:** see rule 30's tests and mutation 1.
3. **One part, one job:** checks, answers, reply reading, and sending are four small files.
4. **A stated contract, checked:** the Modules statement and `sender.py`'s docstring, held by the rule
   tests.
5. **Tests prove behavior, and they run:** see the mutations.
6. **Nothing dead stays:** no unused code.
7. **A document says what the code does:** the docstrings match the code; I corrected one claim in the
   guard's docstring during the work.
8. **Checked by a machine:** `make check` runs every test.

## Standards followed

- **Code Brain road `notifications`:** the sender sends only to alert-hub, with a stable key that holds
  no time or counter (checked), `status: resolved` to close, and gives couldn't send rather than raising
  when alert-hub is down. It doesn't import the estate's helper. Notices (`kind: notice`) are left out,
  as HQ ruled. The road's setup steps are left out, as the handoff says.
- **Code Brain 4 (never silently swallow an exception):** each `except` turns an error into an answer
  with its reason, and says so in a comment.
- **Code Brain 5 (never log secrets):** nothing logs. No reason holds the token, a field's text, or a
  full body.
- **Code Brain 3 (structured logs):** no logging was added.
- **Code Brain 6 and 68:** no `print()`. Each check asks one question and refuses the unmatched case.
- **Infra Brain 591, 592, and 593:** the test token is `made-up-alert-hub-token-for-tests`, with no
  secret's shape. Secret samples come from `sds.record.secret_samples`, joined at run time. The `secrets`
  check passed on the tree and its history.
- **Security standards:** no secret is printed, logged, committed, or put on a command line. The
  database address names no password.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff lint and format and the type
  check passed in `make check`. CI runs on the PR.
- **Infra Brain 212 and 1032:** not applicable, as the handoff says.
