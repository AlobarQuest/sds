Outcome: done

# Report: Change Manager takes the client's acceptance (step 5, piece f3; D-132)

Worker W-463, branch `hq/p2-s5-acceptance-page`, from `cbbecaf`. PR: https://github.com/AlobarQuest/sds/pull/101 (not merged).

## What I built

Each of HQ's eleven choices is built as written.

1. **The read reply's place** (`src/sds/instance/web/record_reply.py`): `_place` calls
   `refusal_to_accept(place)` once, with no round, and adds `MAY_ACCEPT` (its answer is `None`) and
   `REFUSAL` (named through the one `_refusal_name`, whose signature now takes
   `CantAnswer | CantAccept | CouldntRead | None`). It does no check of its own. A null place stays
   null. `wire.MAY_ACCEPT = "may_accept"` sits beside `MAY_ANSWER`. Both module docstrings say what
   the place holds. `read_the_record.py` is unchanged.
2. **Change Manager reads both** (`reading.py`): `PLACE_FORM` gains `MAY_ACCEPT: (bool,)` and
   `REFUSAL: (str, NoneType)`; `Place` gains `may_accept` and `refusal`. The form stays closed.
3. **`caller.accept`** (`caller.py`): `Acceptance(Enum)` with `ACCEPT`/`NOT_ACCEPT` from `wire`,
   beside `Choice`, and in `__all__`. `accept(token, work, round, acceptance, reason=None)` checks
   the token, then raises `ValueError` before sending for a `work` that isn't a `reading.Work`, a
   round that isn't an `int` (a `bool` is refused) or is below 1, an acceptance that isn't an
   `Acceptance`, a reason that isn't text or none, and a reason with `ACCEPT`. The body is
   `{WORK, ROUND, ANSWER, REASON}`. `answer` and `accept` share one `_posted` (send once to
   `ANSWERS`, `_not_stored`, the `STORED` body check, `_logged`), so the reply handling has one
   home. `answer`'s checks and its body's dict literal are as before; only its send-and-reply tail
   moved into `_posted` (see the following small choices). `ALLOWED` is unchanged, and the caller imports
   only `wire` (`test_light_import.py` passes unchanged).
4. **e1b's departure settled**: `test_the_caller.py` holds a test that the body keys `answer` sends
   equal `wire.ANSWER_FIELDS`, and that `accept` sends equal `wire.ACCEPTANCE_FIELDS`, both read
   from what the made-up instance received.
5. **`acceptance_form.py`** (new): `ACCEPTANCE` and `REASON`, each at most once, no other field; a
   blank reason is none; a non-blank reason with accept gives `None`. `posted_acceptance(body)`.
   The form's type and cap are `answer_form`'s, imported by the route (see the following choice).
6. **The route** `ACCEPTANCE = f"{WORK_PAGE}/rounds/{{round}}/acceptance"`, registered for `POST`.
   The origin, session, form type, and cap checks moved from `answer` into one `_form_body`, which
   both routes call. The read again and its 503/refusal pages are one `_works_again`, and the reply
   handling is one `_sent`; `_answered` and the new `_accepted` both use them, and every answer
   route test passes unchanged. `_accepted`: the work by name or 404 `NO_SUCH_WORK`; the posted
   round equal to `str(place.round)` or 409 `MOVED_ON` with nothing sent (a null place too); then
   `caller.accept` once with the read's `place.round`. It doesn't gate on `may_accept`.
7. **The work page** (`pages.py`): `_acceptance(work)` after "Where it stands": with `may_accept`,
   a short line and two forms posting to `acceptance_path(link, round)` (accept: a hidden
   `acceptance=accept`, no reason box; don't accept: a hidden `acceptance=not_accept` and a reason
   box). When the place can't be accepted, fixed text only for `ANSWERED` and `CouldntRead`, and
   nothing otherwise. A work with no link shows `NO_LINK`. Values go through `_e`. `_work_item`'s
   waiting mark also counts `place.may_accept`, with a null place handled.
8. **`page_text`**: `Refusal.CANT_ACCEPT`'s own text, `CANT_ACCEPT_TEXT`, `ACCEPTANCE_HEADING`
   ("Is this what you asked for?"), `ACCEPTANCE_ASKED`, `ACCEPT`, `NOT_ACCEPT` ("Don't accept"),
   and `MOVED_ON`. The `words` check passed with no exception added.
9. **Docstrings**: `change_manager/__init__.py`'s "Takes in" and "Gives out", and the docstrings of
   `page_routes.py`, `caller.py`, `reading.py`, `wire.py`, `record_reply.py`, `pages.py`,
   `page_text.py`, and `acceptance_form.py` say what they now hold.
10. **No route-pinning test changes**: `FIXED_PATHS` stays four; the one pre-authorized callback
    case was added.
11. **Nothing repeats what arrived**: `PostedAcceptance.reason` is `repr=False`; no page shows the
    reason or the token; the routes log nothing; the caller's line is `_logged`'s.

### Small choices I made

- **`answer`'s send-and-reply tail moved into `_posted`.** The handoff says "Don't restructure
  `answer`" and also "the same reply handling". I took the second as the one home for the reply
  handling, and kept `answer`'s checks and body unchanged; every existing `answer` test passes
  unchanged. HQ can reject this: putting the tail back in `answer` and copying it into `accept`
  is a mechanical change.

- **The round's check compares text.** The posted round must equal `str(place.round)`, so `01`,
  `+1`, `١`, or a 5,000-digit number is a 409 with nothing sent, and nothing calls `int()` on what
  arrived (which raises past 4,300 digits).
- **The acceptance form's 400, 413, and 503 pages reuse `NOT_A_FORM`, `TOO_LARGE`, and
  `NOT_RECORDED`.** They speak of "an answer", and an acceptance is the client's answer for a round,
  so I didn't add three near-copies.
- **The section's heading and line**: "Is this what you asked for?" and "Accept this round if the
  result is what you asked for. If you don't accept it, the work ends." Rule 10 is the client
  accepting that the result is what they asked for.
- **`acceptance_form` doesn't re-export the answer form's helpers.** The handoff says to reuse
  `is_a_form`, `body_under_the_cap`, `FORM_TYPE`, and `MOST_BYTES` by import. The route's shared
  `_form_body` imports and uses them for both forms, so `acceptance_form` has no use for them, and an
  unused re-export would be dead (build quality 6).
- **The fixture's home**: `waiting_for_acceptance` is in `tests/change_manager/conftest.py`. It
  asserts the step is `WAITING`, the last visit is Verify, and Verify's last line is `DONE` in that
  round. The new tests' own helpers (`AT_THE_GATE`, `Forms`, `signed_in`) are in
  `tests/change_manager/acceptance/conftest.py`. The route tests import `called`, `Page`,
  `with_cookie`, `OWN`, and `FORM` from `test_answer_route.py`, as
  `tests/instance/web/client_paths/reading/test_rule_23.py` imports from a test module.
- **The read's cases** (`test_whether_it_may_be_accepted.py`) use f2's `CASES` setups after the
  client's request, so the read and the path judge the same cases. `NOT_THIS_ROUND` is left out:
  the read names no round.

## Tests and checks

### Test counts

8,350 collected at `cbbecaf`; 8,524 on this branch (+174).

| File | Before | After |
|---|---|---|
| `tests/change_manager/acceptance/test_rule_10.py` (new) | 0 | 3 |
| `tests/change_manager/acceptance/test_rule_23.py` (new) | 0 | 6 |
| `tests/change_manager/acceptance/test_rule_30.py` (new) | 0 | 9 |
| `tests/change_manager/acceptance/test_the_caller.py` (new) | 0 | 48 |
| `tests/change_manager/acceptance/test_the_form.py` (new) | 0 | 21 |
| `tests/change_manager/acceptance/test_the_page.py` (new) | 0 | 17 |
| `tests/change_manager/acceptance/test_the_route.py` (new) | 0 | 59 |
| `tests/instance/web/client_paths/reading/test_whether_it_may_be_accepted.py` (new) | 0 | 10 |
| `tests/change_manager/test_sign_in_parts.py` | 64 | 65 |
| `tests/instance/web/client_paths/reading/test_the_read_route.py` | 33 | 33 |
| `tests/change_manager/test_reading.py` | 5 | 5 |
| `tests/change_manager/test_pages.py` | 45 | 45 |
| `tests/change_manager/test_rule_30.py` | 85 | 85 |

### `make check`

On `9872700`, with `SDS_TEST_DATABASE` naming my database `sds_test_hq_w_463`, it ended
`all checks: passed`: lint, format, and types passed (624 Python files); tests passed (8,524
collected, 8,524 passed); `recorded failures: 0 failed`; areas passed (625 files of code); words
passed (633 files); secrets passed; secret files passed.

Two earlier runs failed `types`, which `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`
also catches: `body.decode()` on a `memoryview`, then `link_to(...)` as `str | None`, both in
`test_the_page.py`. Both are fixed (`3ef19fa`, `9872700`), and `pyright` on the changed files gives
0 errors.

### CI

Run 47649172182 on `9872700`, the last commit that changes code: success. The commits after it
change only this report. `all checks: passed`, with tests passed (8,524 collected,
8,524 passed), `recorded failures: 0 failed`, and words, areas, secrets, and secret files passed.
The tests check took about 7 minutes 5 seconds (the types line at 12:26:07 UTC, the tests line at
12:33:12 UTC); the whole `make check` step took 7 minutes 23 seconds.

### Mutations

Each was applied to the committed code, the acceptance tests run, and the file restored with
`git checkout`.

1. **Send before the round check** (`_accepted` calls `caller.accept` before the 409): 9 failed,
   154 passed. It fails all 7 cases of
   `test_the_route.py::test_a_round_the_work_doesnt_stand_in_is_a_409_that_sends_nothing`,
   `test_work_not_in_the_flow_is_a_409_that_sends_nothing`, and
   `test_the_round_is_checked_after_the_read_and_before_the_send`.
2. **Accept a reason with accept in the form** (the `ACCEPT` check removed from
   `posted_acceptance`): fails `test_the_form.py::test_a_body_that_isnt_an_acceptance_form_gives_none[acceptance=accept&reason=it%27s+right]`
   and `test_the_route.py::test_a_body_that_isnt_an_acceptance_form_is_a_400[...]` (2 failed, 161
   passed).
3. **Drop `MAY_ACCEPT` from `PLACE_FORM`**: 58 failed, 105 passed. Every read with the key then
   couldn't check, so it fails all three `test_rule_10.py` tests,
   `test_rule_30.py::test_rule_30_a_place_in_its_form_is_read` and
   `test_rule_30_a_place_missing_either_key_couldnt_check[may_accept]`, 14 page tests, and 38 route
   tests.

### Reviews

- The first `/code-review` (high) ran at `fb4ce62` on `main...HEAD`. My local `main` was 82
  commits behind `origin/main`, so it read more than this piece. It found one important issue in
  this change: the types check failed on `work_page(work).body.decode()` in `test_the_page.py`
  (`body` may be a `memoryview`), fixed in `3ef19fa`. It also flagged `round` shadowing the builtin
  in the route, renamed `posted_round`.
- The second `/code-review` (high) ran at `1e8f422` on `origin/main...HEAD`, the 24 files of this
  piece. It found no important issue and five nits:
  1. "Don't accept" ends the work in one click with no confirmation and an optional reason. That's
     the form the handoff (choice 7) and D-132 ("may give a reason") specify; listed under concerns
     for HQ.
  2. The closed form doesn't check that `may_accept` agrees with `refusal is None`. Listed under
     concerns.
  3. The acceptance route reuses the answer's 400, 413, and 503 texts. That's a listed small
     choice.
  4. The strict parse has two copies. Listed under concerns.
  5. `round` names a parameter in `caller.accept` and `acceptance_path`. Both signatures are the
     handoff's own (choices 3 and 7), so I kept them.
- `code-standards risk --repo .` gives `normal`. With `--json` against its default base,
  `origin/main`, it gives `{"high_risk": false, "matches": [], "governance_skipped": false,
  "empty": false}`: the diff wasn't empty and matched no high-risk path. `vendor-review` wasn't
  required, and I didn't run it.

## Files changed

- `src/sds/instance/web/wire.py`: `MAY_ACCEPT` and the docstring.
- `src/sds/instance/web/record_reply.py`: the place's two keys, `_refusal_name`'s signature, and
  the docstring.
- `src/sds/change_manager/reading.py`, `caller.py`, `pages.py`, `page_text.py`, `page_routes.py`,
  and `__init__.py` (docstring only).
- `src/sds/change_manager/acceptance_form.py` (new).
- `tests/change_manager/conftest.py`: `waiting_for_acceptance` only.
- Pre-authorized edits: `tests/instance/web/client_paths/reading/test_the_read_route.py` (the two
  keys at Decide: `may_accept` false, `refusal` `"NOT_WAITING"`), `tests/change_manager/test_reading.py`
  (`PLACE` and its `Place(...)`), `test_pages.py` (the place gains `may_accept` false and
  `refusal` `"STOPPED"`, as it is stopped), `test_rule_30.py` (the second place), and
  `test_sign_in_parts.py` (one callback-target case).
- New tests under `tests/change_manager/acceptance/` (a `conftest.py` and seven test files) and
  `tests/instance/web/client_paths/reading/test_whether_it_may_be_accepted.py`.

## Self-review

- The route doesn't gate on `may_accept`; a test proves the send goes out when the read says
  `ANSWERED` and the instance's `CANT_ACCEPT` gets its page.
- The round sent is the read's `place.round`, an `int`, never the path's text.
- A work named like an acceptance's path (`made-up/rounds/1/acceptance`) is accepted by its own
  name, since `{work:path}` is greedy and the link escapes `/`.
- The done-when tests go through the real instance and the real login token check: the record holds
  `Accepted` at Release in the round, by `Actor(PERSON_AT_THE_CLIENT, LOGIN)`, and the conveyor then
  moves to Release; a second work's `NotAccepted` holds the reason and the work ends with f1's two
  `NOTHING_NEEDED` lines.

## Concerns

- **The strict form parse has two copies.** `acceptance_form.posted_acceptance` repeats
  `answer_form.posted_answer`'s `parse_qsl` call and its duplicate-name check (about ten lines).
  Sharing it means a change to `answer_form.py`, which this handoff forbids. A follow-up could move
  a strict reader (body and fields in, pairs out) into `answer_form` and have both call it.
- **`PendingSignIns.__len__`** (`src/sds/change_manager/pending_sign_ins.py:55`) reads its dict
  without its lock, where `Sessions.__len__` takes it. It was there before this piece; it isn't a
  file I own.
- **"Don't accept" is one click.** The page offers it beside "Accept", with an optional reason and
  no confirmation, as the handoff specifies; once sent, the work ends and the page shows only that
  the round has an answer. HQ may want a confirmation step, or a required reason, later.
- **The place's two keys aren't checked against each other.** A reply with `may_accept: true` and a
  refusal, or `false` with none, passes the closed form; the page goes by `may_accept`. The
  version's `may_answer` and `refusal` have the same gap. The instance always sends them in step,
  from one call. A check in `reading` would cover both.
- **A flake under load**: my first full `make check`, after the first slice, failed once in
  `tests/record/test_rule_29.py` with `the copy can't be read: OperationalError`. The file passed
  alone (50 passed), and every later full run, local and in CI, passed it. `p2-s4-covers-edge-cases-report.md` records
  the same flake. This piece doesn't touch the record.
- **Standards not covered by the handoff**: none came up beyond those listed.

## Rules followed

- **1, 2 (Decide)**: no decision is added or inferred; the acceptance is the client's own act,
  sent only when they post the form.
- **7**: only the signed-in person's acceptance is sent, with their login token; Change Manager
  never accepts for them, and a refused login ends the session.
- **31**: the instance names who accepted from the token; the done-when test shows the record holds
  `Accepted` as `Actor(PERSON_AT_THE_CLIENT, LOGIN)`, a person's acceptance recorded as a person's.
- **8**: not touched; no house rule is involved.
- **5**: the acceptance gates Release; the done-when test shows the work moves to Release only
  after it, and not accepting ends the work without returning to Decide.
- **6**: not accepting ends the work with f1's `NOTHING_NEEDED` lines at Release and Watch and
  report, asserted in the done-when test.
- **21**: the acceptance can be sent again without harm: a double submit gets stored both times.
  Its time limit and reminder are left out, as the handoff says.
- **25**: the caller acts only on the work and round the read names, and its permit is unchanged.
- **30**: the place's two keys are checked in the closed form (`test_rule_30.py`); the form body
  is parsed strictly; the round is checked against the read again.
- **9, 16, 27, 34, 36**: not touched; this piece adds no check, release, or rollback. The route
  sends the round the read gives; Release's fingerprint match is unchanged.
- **10**: the client's acceptance of work they asked for is now sent from Change Manager's page,
  and work SDS's check accepts shows no section (`test_the_page.py`).
- **11**: the record names the person who accepted, through the instance's token check.
- **28**: Change Manager only adds through the instance's path; it edits nothing.
- **12, 18, 19, 24, 26, 14, 15, 33**: not touched; no secret, credential, setting, or instance
  process changes.
- **23**: no page, header, or log line holds the token or the reason (`acceptance/test_rule_23.py`,
  with a positive control that the capture sees the caller's line).
- **35**: not touched; the Warden's stop is the conveyor's, unchanged.

## Build qualities

1. **One home**: `refusal_to_accept` is the one judgment; `_refusal_name` the one namer;
   `_form_body`, `_works_again`, `_sent`, and `_posted` hold code both routes and both calls share;
   the form's type and cap stay in `answer_form`. The strict parse is the exception, under concerns.
2. **Couldn't check**: a place that isn't in its form, a read again that couldn't check, and an
   acceptance with no reply are each couldn't check, never stored.
3. **One part, one job**: the form, the caller's call, the page section, and the route are each
   small.
4. **Stated contract**: `wire` names the keys; the closed form checks them; the body-keys test
   checks each body against `wire`.
5. **Tests prove behavior**: tests were written before their code, and three mutations each fail
   them.
6. **Nothing dead**: no unused re-export; no copy of the answer route's checks.
7. **Documents say what the code does**: the docstrings listed earlier.
8. **Checked by a machine**: `make check`, including `words` and the closed form's tests.

## Standards followed

- **Code Brain 4 (BLOCK)**: no new `except`; `posted_acceptance`'s `ValueError` catch carries a
  `# Not swallowed:` reason and returns "not a form", as `answer_form`'s does.
- **Code Brain 5 (BLOCK)**: the token and the reason are in no log line, page, or answer; the
  posted reason is `repr=False`; tested in `acceptance/test_rule_23.py`.
- **Code Brain 3 (BLOCK)**: the only log line is the caller's `_logged`, unchanged.
- **Road `auth`**: the session's login token is reused from `Sessions`, not rebuilt.
- **Road `error-logging`**: errors are answered with fixed text and a status; the routes log
  nothing.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`**: Ruff, the types check, and
  the tests all run in `make check`.
