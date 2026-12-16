Outcome: done

Finished by a continuation worker after W-594 stopped on the usage limit.

# B4: House rule 7, a security patch starts work and is applied

W-594. Branch `hq/p2-b4-house-rule-7`, merged with `origin/main` at `18d8b0f` (B6a).

## What I built

- **Intake**
  - `modules/npm_registry/advisories.py` and `NpmRegistryReader.vulnerability()` read a known vulnerability in two steps:
    - a POST to the registry's bulk advisory endpoint, for the installed version alone;
    - then, only when an advisory's range holds that version, a GET of the abbreviated document for the published versions.
  - Both replies are checked before use (rule 30). A reply that fails its check is couldn't check, never a pass.
  - `verify/vulnerable_range.py` reads a narrow form of npm's ranges. Anything else (`^`, `~`, `x`, hyphen ranges) is couldn't check.
  - `intake/kinds_of_fact.py` declares `NPM_KNOWN_VULNERABILITY`. Its rule gives `SECURITY_PATCH`, and it can't tell when the fix isn't outside the range.
  - The npm reporter reports one fact per vulnerable dependency, through the "something happened" door.
- **Propose**
  - `SECURITY_PATCH` ("a security patch") is declared beside the two update kinds (D-122). `HOUSE_RULE_KINDS` says house rule 7 covers it.
  - The module writes the version from `SECURITY_PATCH_TEXT`: the restatement, the dependency (installed to fixed), and what it may touch (the manifest and lock file).
  - It also writes a new `advisory` part (its ids and range), so the fingerprint covers what Verify checks against. `record/bodies.py` reads the part back.
  - No fix published: `NotBuilt.NO_NEW_VERSION`. The conveyor stops the work at Propose with that reason, and the alarm raises it to the Warden.
- **Version limits and holds**
  - In `conveyor.py`, a version limit doesn't stop a `SECURITY_PATCH`.
  - When the patch is past a limit, Propose's done line carries `THE_CLIENT_IS_TOLD` and says "the client is told". Change Manager shows the line. Nothing is sent.
  - A hold on that dependency and version still stops the patch.
- **Decide** needs no code change. House rule 7 covers the kind, so Decide is done with `Approval.A_HOUSE_RULE`, and its line names "house rule 7", whatever the directives.
- **Verify**
  - Make is the same toolchain launch as any update, unchanged.
  - The kind's own check fails a new version that isn't later than the old one or that the advisory's range still holds.
  - `dependency_move` already fails a candidate that doesn't lock exactly the approved version.
  - The member's checks and rule 34 run as for any candidate. The security-checks report covers SDS's own repo checks, not a candidate's, so there was nothing to reuse and no copy was written.

## Checks

- **Continuation (W-597):** fast-forwarded to `c77a95a` and changed no code. Local `make check` matched W-594's result: every check passed except tests. The test failures were the 3 recorded ones and the tests that need `SDS_TEST_DATABASE`. CI's `make check` passed on PR #235.
- **Local `make check`:** lint, format, types, areas, words, secrets, secret files, pins, image pins and exception text all passed.
  - Tests: 18,155 collected and 16,972 passed. The failures are the 3 recorded ones plus tests needing `SDS_TEST_DATABASE`; the local Postgres can't serve them, as earlier reports found. CI is the proof (see the PR).
- **`tests/members_and_directives/test_house_rule_7.py`:** 10 tests, end to end through the real conveyor to Decide's approval and Verify's kind check. Covered: no fix, a version limit, a limit not passed, and a hold.
- **Failure paths, each tested:**
  - an advisory or versions reply failing its check (19 cases in `tests/modules/npm_registry/test_rule_30.py`);
  - no fix;
  - a candidate still in the range;
  - a directive only for another kind, or none;
  - a version limit.
- **`code-standards risk`:** `normal`.

## Concerns

- The pinned fingerprint in `tests/propose/test_fingerprint.py` was re-pinned, because the content gained a part. It's the D-160 precedent, under HQ's call (2).
- Pre-release versions: npm leaves a pre-release out of a range unless a comparator names its three numbers. Here it's in, so SDS is stricter than `npm audit` and never calls one safe that npm calls vulnerable. A pre-release is never chosen as the fix.
- A dependency with both a newer release and a known vulnerability starts two works (an update and a patch).
- No real reader of `whats_known` is wired yet (`instance/outside.py` has `not_yet`). In production, Decide can't yet read the house rule kinds; the tests give them. That's outside this piece.

## Calls

- One fact per vulnerable dependency: every advisory whose range holds the installed version is named, and their ranges are joined with ` || `. So the fix is outside all of them, and one dependency gets one work.
- The fix is a published release version later than the installed one, never a downgrade.
- The advisory id is npm's numeric `id`.
- The "no fix" fact still starts work, so Propose can stop it and the Warden is alerted, as the handoff says.
- The Warden's stop is asked again before the advisory read (rule 35).
- I edited `tests/orchestrator/propose/fact/test_rule_30.py` (cases for the two new `NotBuilt` members) and `tests/instance/run/test_runner.py` (6 registry requests a run). HQ allowed both.

## Rules followed

- 1: the patch reaches Make only after Decide's done line, under house rule 7.
- 2: house rule 7 covers the act. New cases are in `tests/members_and_directives/test_rule_2.py` (none, or only another kind's directive; rule 7 can't be turned off).
- 7: SDS changes no directive and approves nothing as the client. The approval is the house rule's.
- 8: house rule 7 applies to every member, and `HOUSE_RULE_KINDS` is its one home.
- 31: the approval is recorded as a house rule's (`A_HOUSE_RULE`). The fingerprint covers the advisory. A new case is in `tests/members_and_directives/test_rule_31.py`.
- 4: the fact enters only through Intake's "something happened" door.
- 5: the flow is unchanged; nothing returns to Decide.
- 6: each stage has its line. Decide's names house rule 7; Propose's says a stop or that the client is told.
- 21: the same values make the same fact and find the same work. A stop raises an alert.
- 25: the module reads only the dependency and version the fact names.
- 30: advisory and versions replies, ranges and fact values are checked before use. No reason repeats the reply.
- 9, 10: Verify's kind check is the machine's acceptance for this work, and Release is unchanged.
- 16: Verify checks the lock file and doesn't take the module's word.
- 27, 34: the kind check reads only the approved version.
- 11: the fact and the version are by the npm registry module, and the lines are the instance's.
- 28: only adds to the record.
- 37: no model is involved.
- 23: the registry read holds no credential.
- 24: not touched.
- 35: the stop is asked before each read and each fact.

## Build qualities

1. The kind, the house rule kinds and `NO_NEW_VERSION` each have one home.
2. Every check here has three answers.
3. The new parts are small modules.
4. Parts talk through `ReadsTheRegistry`, `AdvisoryValues` and the stated kind facts, and each is tested.
5. Tests run.
6. Nothing dead is left.
7. Area statements are updated.
8. The patch's check blocks at Verify.

## Standards followed

- Code Brain 5: no secret, header or request body is logged. Reasons are fixed words.
- Code Brain 4: each caught exception becomes couldn't check or a named reason, with a comment.
- Code Brain 3: no new logging.
- Infra Brain 2, 591-593: no secrets or tokens are committed. The registry read uses none.
- Infra Brain 211: the PR targets `main`.
- Roads (linting, CI gate, testing): `make check` lint, format and types pass, and tests are written first for each rule.
