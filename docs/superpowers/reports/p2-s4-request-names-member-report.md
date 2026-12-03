Outcome: done

# Build report: a client's request names its member (HQ decision D-107)

Worker W-394. Branch `hq/p2-s4-request-names-member`, from `origin/main` at `8ab4944`. Before the
final push, `origin/main` at `b1222f2` (#37) was merged in as `14b0dc7`. PR: https://github.com/AlobarQuest/sds/pull/38 (not merged).

## What was built

- **The request carries its member.** `Request` has `member: str`, the member's own name as the
  client names it. It's checked as the other fields are:
  - `_not_whole`: text, not blank (`NOT_A_REQUEST`).
  - `_over_a_cap`: the 512-byte key-text cap (`CANT_BE_KEPT`), before anything reads it whole.
  - `_holds`: the request's own login token (`A_SECRET`).
  - The secret screen through `refusal_of` (`A_SECRET`).
  - `fits_a_text_column`, as the text is (`CANT_BE_KEPT`), because `refusal_of` skips the body.
- **One reader of the members.** `sds.intake.members` holds `members_in` and `CantReadMembers`. They
  moved unchanged from `something_happened.py`, which imports them. No second copy exists.
- **The path's signature and order.** The path is `add_a_request(record, checker, members,
  arrived)`. `members` is a `Portfolio`, or `Unread` with the reason, as at the "something
  happened" door. The checks run in this order:
  1. `_checked` checks the type and the token, then everything about what arrived.
  2. `members_in` reads the members. Members it can't read give couldn't check with the reader's
     reason.
  3. The member is looked up by its own name among the portfolio's members. One the portfolio
     doesn't hold is refused as `Refusal.NOT_A_MEMBER`, with no detail, so the answer doesn't echo
     what arrived.
  4. `_entry` builds the `Requested` from the member found and screens it again, then `_store`
     adds it.
- **The entry names the member.** `Requested` has two texts, `client` and `member`, checked in
  `__post_init__` as not blank. The path fills both from the `MemberName` the portfolio gave, never
  from what arrived. `bodies.py` keeps both in the JSON body and reads them back. `samples.py`'s
  `every_kind` gives the sample non-ASCII values, so the record's conformance, round trip,
  migration, and rule 29 tests cover them. No migration was needed: the body is JSON, and the key
  is unchanged.
- **Repeats and conflicts.** The entry's equality includes `client` and `member`, so the record's
  existing conflict rule covers them. The same request with the same member is stored again and
  adds nothing. Another member under a stored name is refused as `ANOTHER_REQUEST`.
- **The contract.** `AddARequest` takes `members`. `sds.intake.request_conformance` builds its own
  portfolio of two members. It gains or extends these points:
  - A member that isn't the client's is refused as `NOT_A_MEMBER`, adds nothing, and the answer
    doesn't repeat it.
  - Unread members, and members that aren't a portfolio, give couldn't check and add nothing.
  - A refused login is refused for its login whatever the members are, which proves the order.
  - A wrong field, including a blank member, is refused whatever the members are.
  - A secret in the member is refused, with the portfolio and with unread members.
  - Another member under a stored name is a conflict.
  - Every stored entry must equal one that names the client and the member.
- **Documents.** The area's statement (`src/sds/intake/__init__.py`), the module docstring, and
  the protocol's docstring say what the path now does. The Propose area's statement is unchanged.

## Tests and checks run

- Collected tests: 3,705 at `8ab4944`; 3,728 with this change alone (`76698e5`, 23 added); 3,792
  after merging #37, which adds 64.
- `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_394 make check` on `76698e5`: `all
  checks: passed`, 3,728 collected, 3,727 passed.
- The same on the merge `14b0dc7`:
  - lint, format, and types: passed (256 Python files).
  - tests: passed (3,792 collected, 3,791 passed).
  - recorded failures: rule 2's listed test only, unchanged.
  - areas: passed (257 files); words: passed (265 files); secrets: passed.
  - `all checks: passed`.
- `4313ce2` changes one docstring after `76698e5`; CI ran on it.
- CI: see the following section.
- `code-standards risk --repo .`: `normal`, so `vendor-review` wasn't run.
- `/code-review` (medium) on `main...HEAD`: four findings. "Self-review" covers how each was handled.

### CI

PR #38's `make check` job (run 47131488384, on `4313ce2`) succeeded: `tests: passed (3728 tests
collected, 3727 passed)` and `all checks: passed`. The tests check took 13 minutes 5 seconds, from
`types` at 14:51:48 UTC to `tests` at 15:04:53 UTC. That's under the 15-minute revisit line. The
whole `make check` step took 13 minutes 19 seconds.

### Mutations

Each mutation was applied to the source, the intake and record tests were run, and the source was
restored.

1. **The member check removed.** The path takes a member the portfolio doesn't hold. Three tests
   fail: `test_rule_30_a_member_that_isnt_the_clients_is_refused_and_adds_nothing` and both
   `test_the_path_meets_its_contract_*`, whose reason is "a member that isn't the client's isn't
   refused as one".
2. **The member dropped from the stored body.** `_requested_body` leaves out `member`, and
   `_requested` reads it back as `""`. 166 tests fail and 46 error, across the record's round trip
   and conformance and the intake tests.
3. **The members read before the token.** `members_in` runs before `_checked`. Four tests fail:
   `test_rule_30_a_refused_token_never_reads_the_members`,
   `test_rule_30_a_refused_request_says_nothing_about_the_members`, and both
   `test_the_path_meets_its_contract_*`.

## Files changed

- `src/sds/intake/members.py` (new): the one reader of the client's members.
- `src/sds/intake/add_a_request.py`: the member on `Request`, the members argument, the order, and
  the entry from the portfolio.
- `src/sds/intake/something_happened.py`: uses `sds.intake.members`.
- `src/sds/intake/request_conformance.py`: the members in the contract and its points.
- `src/sds/intake/__init__.py`: the area's statement.
- `src/sds/orchestrator/entries.py`: `Requested` only, with `client` and `member`.
- `src/sds/record/bodies.py`, `src/sds/record/samples.py`: the body and the sample.
- `tests/intake/`: `conftest.py`, `test_add_a_request.py`, `test_request_conformance.py`,
  `test_rule_11.py`, `test_rule_23.py`, `test_rule_28.py`, and `test_rule_30.py`.

`secret_samples.py` and `record/conformance.py` needed no change, and `tests/record/` none either:
the sample in `every_kind` carries the new fields through them.

## Self-review

- **The screen before the members.** `refusal_of` needs an entry, and the entry's `client` comes
  only from the portfolio, which is read after what arrived. So `_checked` screens a `Requested` built from
  what arrived, with the member's own name standing in for its client's, and never stores it. The
  stored entry is screened again in `_entry`, which covers the client's name from the portfolio.
  This keeps the record's screen as the one screen; the alternative was a second screen for loose
  texts. It costs a second screen of up to 64 KiB of text.
- **Review finding: a stored row from before this change.** A `Requested` body without `client`
  and `member` no longer reads back. sds isn't deployed and no record outside the tests holds a
  `Requested`, so no migration or default was added. Any future deploy starts from this shape.
- **Review finding: a repeat after the member leaves the portfolio.** A request stored for a member
  that's since left the portfolio is refused as `NOT_A_MEMBER` when sent again, and gives couldn't
  check when the members are unread. That follows the handoff's order: the members are checked
  before the record, and the model's D-107 bullet: Intake "refuses the request otherwise". The
  retry does no harm (rule 21), but it isn't answered "stored". A member leaving is left until after
  Phase 2 in the model. If HQ wants
  a repeat answered "stored" whatever the members say, the record must be read before the members.
  That reverses part of the order and is HQ's call.
- **Review finding: the client's name isn't held to a column's characters.** It comes from a
  `Portfolio` inside SDS, already checked as a name. `_entry` screens it for secrets; a NUL in it
  would come back from the record as `CANT_BE_KEPT` or couldn't check, never stored. Left as is.
- **Review finding: the cap docstring's layout.** Fixed in `4313ce2`.
- `Requested.__post_init__` checks its two names inline, as it checks `text`, rather than with
  `sds.members_and_directives.declared.require_a_name`. That keeps the orchestrator from depending
  on members and directives.

## Small choices made

- The argument order is `(record, checker, members, arrived)`: the something-happened door's
  `(record, members, reported)`, with the checker where it was.
- The member's name is held to the 512-byte key-text cap, as a member's name is in a member's
  record.
- `NOT_A_MEMBER` carries no detail, so a refusal doesn't echo what arrived.
- One `tests/intake/` test was dropped as redundant before commit: a `Portfolio` can't hold another
  client's member, so the not-a-member test covers it, as the handoff says.

## Concerns

- **Who asked and the portfolio's client aren't joined** (left out on purpose; #29 follow-up 5).
  The login check names the one login in the instance's settings, and the members are the
  portfolio's. No code checks that the person who asked belongs to the portfolio's client.
- **Test database name.** The SDS HQ worker rules give `orchestrator_test_hq_<id>` for orchestrator
  work. This is sds, and earlier sds workers used `sds_test_hq_w_<n>`, so I used
  `sds_test_hq_w_394`, which I created. It's left in place; drop it with `dropdb sds_test_hq_w_394`.
- **The tests check's time in CI is 13 minutes 5 seconds**, within 2 minutes of the 15-minute
  revisit line. This change adds 23 tests; the time is mostly the existing suite.
- **No broken path isolates another member under a stored name.** The conformance point
  `_a_conflict_is_refused` checks it, but the existing conflict breakers fail on the text case
  first. `test_another_member_under_a_stored_name_is_a_conflict_and_the_same_one_adds_nothing`
  covers the behavior.
- No standard was missing for this work: it adds no logging, and touches no infrastructure.

## Rules followed

- **4 (one front door).** The request enters at Intake, through the path, and its entry is at
  Intake, round 1. `tests/orchestrator/test_rule_4.py` is untouched, as the handoff says.
- **5 (the flow runs one way).** Not touched: the path adds one entry at Intake and moves nothing.
- **6 (every stage is accounted for).** Not touched: the path writes no stage line. The conveyor's
  first step still moves the stored request to Intake (`test_add_a_request.py`).
- **11 (the record names who acted).** The entry's actor is still the person the checker names.
  The rule 11 tests at this path take the members and pass unchanged otherwise.
- **12 (an instance holds only its own client's secrets).** Not touched: no secret is read or held.
  The token stays a `SecretValue`, passed to the checker.
- **21 (work never waits silently; a retry is safe).** A request sent again with the same member
  adds nothing. A refused or couldn't-check answer adds nothing, so a retry is safe.
- **23 (a secret never appears in a log or the record).** A secret's shape in the member is
  refused before the members are read, and the answer doesn't repeat it (rule 30 test, conformance
  point). The existing rule 23 tests run with the members and pass. No answer repeats the token or
  the text, and a `NOT_A_MEMBER` refusal doesn't repeat the member.
- **24 (an exposed secret is dealt with at once).** Not this piece: its test is step 6's.
- **28 (SDS only adds to the record).** The path only adds; another member under a stored name is
  refused and the stored entry stays (the rule 28 tests and
  `test_another_member_under_a_stored_name_is_a_conflict_and_the_same_one_adds_nothing`).
- **30 (everything from outside is checked before it's used).** The member is checked for type,
  blankness, size, characters, and secrets, then against the client's members. The rule 30 test at
  this path was extended first, in `feeca80`, before the code in `76698e5`.
- **35 (the Warden's stop outranks everything).** Not touched: the path starts no acting.
- **Build qualities.**
  1. The members reader has one home, `sds.intake.members`.
  2. Unread members give couldn't check, never stored or refused.
  3. The path is split into `_checked`, `_entry`, and `_store`, under Ruff's complexity limit.
  4. The contract is checked by `check_add_a_request`, and each new point has a broken path that
     fails it.
  5. The tests run, and three mutations each fail them.
  6. The old private reader is removed.
  7. The docstrings say what the path does.
  8. Not touched.

## Standards followed

- **Code Brain 4 (never silently swallow an exception).** Each `except` gives couldn't check with
  the error's type or the reader's reason, and carries an inline comment. A portfolio failure
  becomes couldn't check and is never stored.
- **Code Brain 5 (never log secrets).** Nothing is logged. No answer repeats the token or the text,
  and the rule 23 and conformance tests check it.
- **Code Brain 3 (structured logs).** Not applicable: no logging was added.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`.** Ruff lint and format and
  mypy pass under `make check`, which CI runs. Behavior is tested in-memory and on PostgreSQL, and
  the conformance check proves the contract.
- **Roads `secrets-handling`, `db-access`, and `auth`.** No rules. Test tokens are made at run
  time, and no real credential is used.
