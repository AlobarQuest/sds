Outcome: done

# Report: the footprint's Release part (W-499)

## What I built

- `src/sds/members_and_directives/footprint.py`, beside `version_limits.py`:
  - `Deploys` (frozen, keyword-only): `member`, `app` (the landlord's name for the app),
    `running_commit_host`, and `running_commit_path`. It refuses, at construction, a member that
    isn't a `Member`, an app that `landlord_replies.is_a_name` refuses, a host that doesn't
    `fullmatch` `outbound.HOST`, and a path that doesn't `fullmatch` `outbound.PATH`.
  - `DoesntDeploy` (frozen): `member` only, refusing a member that isn't a `Member`.
  - `ReleasePart = Deploys | DoesntDeploy`.
  - `ReadsReleaseParts`, a `Protocol` with `release_part(member: MemberName) -> tuple[Member,
    ReleasePart]`. Its docstring says it raises when the footprint can't be read, including when
    none is kept: a member with no footprint kept is unread, never one that doesn't deploy.
  - Every refusal names the fact that's wrong, never the value given.
- `src/sds/members_and_directives/__init__.py`: one sentence each in "Takes in" and "Gives out".

Small choices I made, which the model leaves open:

- The reader's method is named `release_part`.
- `DoesntDeploy` takes `member` positionally as well as by keyword (one field, as `Member` does);
  `Deploys` is keyword-only, as HQ chose.
- Both types share one member refusal text: "a footprint's Release part is for a member".
- A small private `_fits(shape, text)` helper does the `isinstance` plus `fullmatch` test for host
  and path. `is_a_name` already does the same for the app.

## Tests and checks

Tests were written first and failed at collection (no module), then passed.

- `tests/members_and_directives/test_footprint.py`: each value built from good parts; a
  `DoesntDeploy` can't be given an address (by position or by keyword); a `Deploys` can't be built
  without its name and address; a `Deploys` can't be built by position; neither value can be
  changed.
- `tests/members_and_directives/test_rule_30.py`: one test for each check (member for each type,
  app name, host, path), each with several wrong values (upper case, empty, 64 characters, leading
  or trailing hyphen, underscore, space, `None`, an `int`, `bytes` for the app; no dot, upper case,
  trailing dot, space, empty, `None`, an `int` for the host; no leading slash, a space, a lone `%`,
  empty, `None`, an `int` for the path). Each asserts the refusal holds none of the given values,
  including a marked value placed in the other fields. One test shows the 63-character name and an
  escaped path are taken.
- 36 new tests; `pytest tests/members_and_directives`: 173 passed.
- `code-standards risk --repo .`: `normal`, so no vendor review was needed.
- `/code-review` (medium) ran on the diff; see the self-review.
- `make check`: `all checks: passed`, 9,811 tests; see the following section.

## make check

Local run on the merged tree (`origin/main` at `b635299`), with
`SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_499` (I created that database; it didn't
exist and the first run's database tests couldn't connect):

```
lint: passed (748 Python files)
format: passed (748 Python files)
types: passed (748 Python files)
tests: passed (9811 tests collected, 9811 passed: ...)
recorded failures: 0 failed
areas: passed (749 files of code)
words: passed (757 files)
secrets: passed (910 files, and 1743 versions of files and 164 commits)
secret files: passed (3 patterns of secret files)
pins: passed (53 locked dependencies and direct requirements)
all checks: passed
```

The first local run failed on lint (a line over 100 characters), types (Pyright refused the tests'
positional calls that prove a `TypeError`), and words ("carries" in the module docstring). I
reworded and rewrapped, and the tests now make those calls through a small `by_position` helper
typed `Callable[..., object]`, with no suppression comment.

CI on PR #136 (run 48573296451, commit `ed6785c`), conclusion `success`:

```
tests: passed (9811 tests collected, 9811 passed ...)
recorded failures: 0 failed
areas: passed (749 files of code)
words: passed (757 files)
secrets: passed (910 files, and 1741 versions of files and 164 commits)
all checks: passed
```

This commit adds only these CI lines to the report; CI runs again on it.

## Files changed

- `src/sds/members_and_directives/footprint.py` (new)
- `src/sds/members_and_directives/__init__.py` (area statement, choice 7 only)
- `tests/members_and_directives/test_footprint.py` (new)
- `tests/members_and_directives/test_rule_30.py` (new)
- `docs/superpowers/reports/p2-s4-footprint-release-part-report.md` (this report)

No existing test, and no file outside those the handoff lists, changed.

## Self-review

`/code-review` gave four findings:

1. The module first said the host and path are judged "as the outbound guard judges them". The
   guard does more than the two shapes: it also resolves dot segments and refuses an escaped dot
   segment (`/%2e%2e/x`), and asks the permit. HQ's choice 4 names `HOST` and `PATH` `fullmatch`
   only, and the guard's further check is a private function in another area, so I kept the check
   as HQ chose and corrected the docstring: the host and path are judged "by the outbound guard's
   shapes", and the guard still judges every request it sends. Raised under concerns.
2. `HOST` accepts a dotted IPv4 literal such as `169.254.169.254`. That's the guard's shape, and
   the permit is the gate for where a request may go; no rule here states otherwise. Under concerns.
3. Some wrong values (`""`, `None`, `7`) can't show that a refusal repeats a value. Other cases in
   each test are distinctive strings, and every test also places a marked value in the other
   fields, so each refusal is tested against a value it could leak. Not changed.
4. The order of checks when several fields are wrong is untested. No contract states an order, so
   I added no test for it.

No suppression comment was added. The import of `identity_and_secrets` from
`members_and_directives` makes no cycle: importing `footprint` and `identity_and_secrets.store`
together works, and nothing imports `footprint` yet.

## Concerns

- A path such as `/%2e%2e/admin` fits `PATH`, so a `Deploys` takes it, and the outbound guard
  refuses it only when the running-commit read sends. If onboarding needs to refuse it when the
  footprint is kept, the guard's dot-segment test could be made public in `outbound.py` (one home)
  and called here. That's a change in `identity_and_secrets/`, outside this handoff.
- A host may be an IPv4 literal, as the guard's `HOST` allows. Whether a member's running-commit
  address must be a DNS name isn't stated by the model; the permit decides where a request goes.
- `make check` is slow locally (over 10 minutes); this isn't a finding about the change.

## Rules followed

- **30** (checked before it's used): `tests/members_and_directives/test_rule_30.py`, one test for
  each check: the member (`test_rule_30_a_part_that_deploys_is_for_a_member`,
  `test_rule_30_a_part_that_doesnt_deploy_is_for_a_member`), the app's name
  (`test_rule_30_the_app_is_a_name_the_landlord_gives`), the host
  (`test_rule_30_the_running_commit_host_is_a_host`), and the path
  (`test_rule_30_the_running_commit_path_is_a_path`). The test that no footprint kept is unread is
  left for the join, as the handoff says; the reader's docstring states it.
- **18, 19**: wait for step 6 (an instance exists). No rule test written, as the handoff says. This
  change holds no credential and opens no path from a member's app.
- **23**: no secret is held, logged, or put in a refusal.
- **5, 6, 9, 10, 11, 21, 25, 26, 27, 28, 36**: don't apply. No stage, call, record entry,
  candidate, rollback, or access is touched. (26: the value gives no part of an instance any access.)
- **14**: no instance-specific code; the value is the same in every instance.
- **15, 33**: no instance creation process or pinned code changes; no dependency was added.
- **35**: no lane or acting is added, so the Warden's stop is untouched.

## Build qualities

1. One home: the app name is judged by `landlord_replies.is_a_name`, and the host and path by
   `outbound.HOST` and `PATH`, imported, never copied.
2. No default makes "doesn't deploy" out of a missing fact: `DoesntDeploy` is its own type, and
   the reader raises when no footprint is kept.
3. One small module: two values, a type alias, and a reader contract.
4. The reader is a stated `Protocol`; the values check their own parts at construction.
5. 36 tests prove behavior and run in `make check`.
6. Nothing dead: every name is used by a test or is the contract the join will use.
7. The module docstring and area statement say what the code does; the docstring was corrected
   after review (finding 1).
8. No new standard is introduced.

## Standards followed

- **Code Brain 5** (never log or echo secrets): no log line; refusals name the fact, never a value,
  and tests prove it.
- **Code Brain 4** (never silently swallow an exception): no exception is caught.
- **Code Brain 3** (structured JSON logs): no log line is added.
- **Code Brain 8** (no internals in an answer): refusals are fixed texts naming what's wrong.
- **linting-formatting, ci-gate, testing-strategy**: Ruff format and check run in `make check`;
  tests sit in the area's test directory and were written first.
