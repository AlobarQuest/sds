Outcome: done

# Report: a Closed or Cancelled entry says what was done at the stage where the work stood (step 4; D-151)

Worker W-521. Branch `hq/p2-s4-closed-entry-text`, from `origin/main` `42d8002`, with `origin/main`
`1cb95ed` merged in (a workflow-only change).

## What I built

- **`Closed` and `Cancelled` have a new `account: str | None = None` field** (`src/sds/orchestrator/entries.py`).
  `check_account` is shared by both entries. It refuses text that is blank or isn't a `str`. It also refuses any
  account on an entry before Make. The account is part of the entry's equality, so two acts built from the same
  record are one entry, and two built from different records conflict. `FROM_MAKE` moved from `place.py` to
  `entries.py` so both modules read it from one place. `place.py` now imports it; its meaning is unchanged.
- **A new texts module, `src/sds/orchestrator/stage_account.py`.** It holds all the fixed texts. `account_of(place,
  entries)` fills them mechanically from the record (no model is involved):
  - **Make:** "Make had made the candidate `<commit>`, on the base `<base>`". If the candidate has no commit it
    says "Make had made a candidate with no commit"; if nothing was made, "Make had made nothing yet".
  - **Verify:** "Verify had `<the candidate as above | a candidate with no commit | no candidate>`", followed by
    "; Verify's check had given its line: `<outcome>`" or "; Verify's check hadn't given its line".
  - **Release:** one of three texts:
    - "Release had merged `<the candidate>`, and hadn't deployed it";
    - "Release hadn't merged `<the candidate>`";
    - "Release couldn't check whether it had merged `<the candidate>`". This is the couldn't-check answer and is
      never reported as not merged (build quality 2).

    "The candidate" names the merged commit and its base. If Release's own line is already in the record before
    the move to Watch and report (a narrow window the review found), the text says "Release had given its line:
    `<outcome>`" instead.
  - **Watch and report (close only):** one of four texts:
    - "Watch and report read that the app runs the commit `<commit>`": the latest running-commit read reply;
    - "Watch and report couldn't check the running commit": a couldn't-check reply, a reply that isn't the
      module's own, or one that doesn't parse;
    - "Watch and report had no reply yet to its read of the running commit";
    - "Release deployed no app, so Watch and report had nothing to read".

    The reply is read strictly with `running_commit.read_reply`, against the host and path from its own `Called`
    ask in the record (rule 30). Neither the host nor the path goes into the text. Watch and report's own line is
    unchanged.
  - **Before Make:** no text (`None`). This was my choice. Nothing was made, and storing nothing keeps a new
    before-Make row the same as every row already stored.
- **`Act.made(place, kept, who, at)`** (`one_act.py`) now receives the entries the read returned and fills in the
  account. `take` passes them through. `_Retry.made` in `retry_the_work.py` gets the same signature and ignores
  `kept`; see concerns.
- **Record:** `bodies.py` writes `{}` when there is no account and `{"account": …}` when there is one. On read the
  field is optional, so stored `{}` rows still read, as entries with no account. No migration was needed. In
  `samples.py`, the sample `Cancelled` (at Verify) now carries an account, and the sample `Closed` (at Propose)
  keeps none, so both forms round-trip. `conformance.py`'s secret point adds a `Closed` whose secret is only in
  its account. `secret_samples.py` needed no change.
- **`release/not_deployed.py`:** a small shared helper. `merged_but_not_deployed_at(place, entries, round)` is the
  old body of `merged_but_not_deployed`, which now calls it with the close's round, so its behavior is unchanged.
- Readers and the wire are unchanged.

## Tests and checks run

- New tests, all written before the code: 75, from 11,265 collected at `42d8002` to 11,340 after the merge. No
  existing test changed.
  - `tests/orchestrator/closed_entry_text/test_rule_6.py`, through the real act:
    - cancel at Make, with and without a `Made`;
    - close at Make (stopped on budget), with and without a `Made`;
    - cancel at Verify, before and after Verify's line;
    - close at Verify, after a failed line and after a line the record refused;
    - before Make, no text for a cancel or a close;
    - the stage where the work stood gets no second line, for a cancel and for a close.
  - `.../later_stages/test_rule_6.py`:
    - Release: merged (done or already there), refused, no reply, couldn't check, and after Release's done line;
    - the Warden's close of stuck merged work, through the act;
    - Watch and report: the app reported another commit, the read couldn't check, no reply yet, and no app
      deployed;
    - Watch and report's own line still holds no read part.
  - `.../test_rule_21.py`, for both cancel and close:
    - a second take is refused as already ended and adds nothing;
    - two acts built from the same record make one entry, and both answer stored;
    - an act built from a newer record wins, and the older one is refused as already closed or already
      cancelled, not an error.
  - `.../test_rule_23.py`: each secret shape in the account is refused by the record's screen for both kinds, and
    the refusal doesn't repeat it.
  - `.../test_the_entries.py`: blank or non-text accounts are refused; an account before Make is refused; `None`
    is accepted at any stage; the same text is a repeat and a different text is a conflict.
  - `tests/record/closed_entry_text/test_rule_28.py`:
    - a stored `{}` row reads back with `account is None`;
    - no account writes `{}`;
    - a text with unusual characters round-trips;
    - on PostgreSQL, both forms are kept and read back.
- Local runs:
  - `ruff check`, `ruff format --check`, and `pyright` on `src` and the new tests: clean.
  - The words check passes.
  - `uv run pytest` with `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_521`: every test
    outside the record's role-login tests passes. The failures are all `fe_sendauth: no password supplied`, because
    those tests log in as their own roles: `tests/record/test_migrations.py`, `test_rule_29.py`, `test_engine.py`,
    `test_rule_28.py`, `tests/instance/web/test_health.py`, the `[on PostgreSQL]` intake, decide, and cancel tests,
    and the two new PostgreSQL tests in `tests/record/closed_entry_text/test_rule_28.py`. That is the host
    (`pg_hba`), not this change. CI is the proof for those.
- `make check`: see Proof.
- `code-standards risk`: **normal**, so `vendor-review` wasn't needed.
- `/code-review` (medium) gave two findings:
  1. A close at Release after Release's done line would have said "hadn't merged". **Fixed**: it now names the
     line, and a test covers it.
  2. A resent act after a newer record is refused, not stored. **No change.** Before this change, a resend after a
     stored close or cancel was already refused by `may`. The race answer "already closed" is what the handoff
     asks for.

## Proof

- Collected line: `11340 tests collected` (11,265 at `42d8002` plus the 75 new tests; `1cb95ed` adds none).
- PR: https://github.com/AlobarQuest/sds/pull/163
- CI run `48835317371` (the PR's `Check`), on the branch head before this report-only commit: success, with
  `tests: passed (11340 tests collected, 11340 passed` and `all checks: passed`, so the PostgreSQL role tests pass
  there.
- Local `make check`: lint, format, types, areas, exception text, pins, secret files, secrets, and words passed.
  Tests failed only on the host's role logins (`fe_sendauth`), as described above.
- The test database `sds_test_hq_w_521` was dropped after the run.

## Files changed

- `src/sds/orchestrator/entries.py`, `one_act.py`, `place.py` (import of `FROM_MAKE` only), `retry_the_work.py`
  (signature only), and the new `stage_account.py`.
- `src/sds/record/bodies.py`, `samples.py`, `conformance.py`.
- `src/sds/release/not_deployed.py` (the shared helper).
- New tests: `tests/orchestrator/closed_entry_text/` (conftest, `test_rule_6.py`, `later_stages/test_rule_6.py`,
  `test_rule_21.py`, `test_rule_23.py`, `test_the_entries.py`) and `tests/record/closed_entry_text/test_rule_28.py`.

## Existing tests changed

None. Hand-built `Closed(...)` and `Cancelled(...)` still work because `account` defaults to `None`. No existing
test pinned these entries' body.

## Self-review

- The first version used an `Ended` base class. Two existing tests list every entry kind as a direct `Entry`
  subclass, and it broke them. I replaced the base class with a shared `check_account` function, which follows the
  existing `_check_reason` pattern.
- `Act.made` raises `TypeError` if its entry isn't a cancel or a close. This narrows the type for pyright and states
  the existing contract: other acts supply their own `made`.

## Concerns

1. **`retry_the_work.py` changed, and the stop point doesn't list it by name.** It's inside
   `src/sds/orchestrator/`, but the handoff's parenthetical names specific files. The only change is that
   `_Retry.made` takes the new `kept` parameter, because the shared `Act.made` signature changed; it doesn't use
   it. `place.py` changed by one import, from moving `FROM_MAKE`. If HQ reads the list as exhaustive, these two
   lines are the deviation.
2. In the Make and Verify texts, a candidate without a commit is named only as "a candidate with no commit". Its
   statement items are not listed, so nothing beyond commits and fixed words reaches the entry (Code Brain 5).
3. The PostgreSQL role tests can't run on this host. CI is their proof.

## Follow-ups

- Show the account in Change Manager and the client's record reply (no reader changed here).

## Rules followed

- **5:** nothing returns; the act adds one entry where the work stands.
- **6:** the close or cancel is the stage's account and says what was done there. The stage still gets no second
  line, and tests cover this for both acts.
- **21:** a repeat stays a repeat: an act built from the same record makes an equal entry. A take that loses the
  race answers "already closed" or "already cancelled". Tests cover both.
- **25:** the act touches only the record for the work it names. Nothing is deleted.
- **30:** the running-commit reply is read strictly, against its own call's host and path, and only when the
  module itself replied. Candidate commits come from checked `Candidate` values.
- **9, 10, 16, 27, 34, 36:** not changed. The account only reads what Verify and Release recorded. A person's reply
  to the read never counts (16).
- **11:** the entry still names the Warden or the client from the token checker.
- **28:** stored `{}` rows still read and no row is rewritten. Tests cover this in memory and on PostgreSQL.
- **37, 18, 35:** not touched.
- **23:** only commits, an outcome's value, and fixed words reach the account. The record's screen covers the new
  field, which tests and the conformance point show.

## Build qualities

1. The texts live in one module. Merged-but-not-deployed is read through one shared helper, and `FROM_MAKE` is
   defined once.
2. Couldn't check at Release and at Watch and report gets its own text and is never reported as not merged or as
   fine.
3. `stage_account.py` is small and does one job.
4. The contract is the entry's `check_account` together with the record's body, and tests check both.
5. 75 new tests run.
6. No dead code. The no-commit text is reachable through a statement-only `Made`.
7. Docstrings were updated: `entries.py`, `one_act.py`, `not_deployed.py`, `conformance.py`, and the new module.
8. The words, types, lint, and secret checks all run in `make check`.

## Standards followed

- **Code Brain 5 (BLOCK):** only commit ids, an outcome's value, and fixed texts reach the entry. No address, reply
  text, or secret does, and the record's screen refuses one anyway.
- **Code Brain 4 (BLOCK):** nothing is swallowed. An ask the record can't parse becomes the stated
  couldn't-check text, with a comment saying so. Release read errors stay `None` and become stated text.
- **Code Brain 3 (BLOCK):** no log lines were added.
- **linting-formatting, ci-gate, testing-strategy:** ruff and pyright are clean, the gate is `make check` with CI,
  and the tests are behavioral and named by rule. Exception types are matched, never their text.
