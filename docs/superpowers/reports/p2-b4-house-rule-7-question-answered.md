# B4 (house rule 7): a question for HQ

W-594, branch `hq/p2-b4-house-rule-7`. Two commits are on the branch, not yet pushed.

## What's built, in my own areas

- `verify/vulnerable_range.py`: reads a narrow form of npm's ranges (anything else is couldn't check), and finds the lowest published fix.
- `modules/npm_registry/advisories.py` and `reader.vulnerability()`: the bulk advisory POST, then the abbreviated document's versions. Both are checked under rule 30.
- `intake`: the fact kind `NPM_KNOWN_VULNERABILITY`, and the reporter reports it.
- `members_and_directives`: `SECURITY_PATCH`, and `HOUSE_RULE_KINDS` (house rule 7 covers `SECURITY_PATCH`).
- Propose: `SECURITY_PATCH_TEXT`, and `NotBuilt.NO_NEW_VERSION` for "no fix published". The conveyor's existing stop already raises the alert.
- Decide needs no code change. `tests/members_and_directives/test_house_rule_7.py` runs the real conveyor through Decide's house rule 7 approval, and covers the no-fix stop. Rules 2 and 31 gained cases.

Everything wired today (`KINDS_OF_CHANGE`, `NPM_TEXTS`, `KINDS_OF_FACT`, `NpmRegistryReader`, `KIND_CHECKS`) picks this up without an edit to `instance/wiring.py`.

## What's blocked

Three pieces of the handoff need edits in W-592's areas. W-592's branch (`f5a0825`, no PR yet) already edits both files.

1. **A version limit must not stop the patch, and the record must say the client is told.** The conveyor applies the version limit to every version that holds a dependency, in `_propose_from_a_fact` → `_why_propose_ends_it`. That is in `src/sds/orchestrator/conveyor.py`.
   - My plan: skip the limit check when the version's kind is `SECURITY_PATCH`.
   - When the patch is past a limit, Propose's done line carries a new stated fact in `kind_of_work`, "past the client's version limit; the client is told". Change Manager shows it, which is a one-line edit to `page_text.py`.
   - Holds (rule 36) still apply to a patch. Tell me if they shouldn't.
2. **Verify's kind check needs the advisory's vulnerable range.** A kind check gets only the approved `ProposalVersion` and the candidate.
   - My plan: add an `advisory` part to `ProposalVersion`'s content (the ids and the range), null for every other version, so the fingerprint covers it.
   - That changes `src/sds/record/bodies.py` to read the part back, and `record/samples.py`. It also changes every stored version's encoding (`"advisory": null` is added). As far as I know no instance has stored versions yet (sds deploys nowhere).
   - `SECURITY_PATCH`'s kind check then reads `version.advisory.vulnerable` and fails a new version that the range still holds. The existing `dependency_move` check already fails a candidate that doesn't lock exactly the approved version.
3. Until (2) lands, `KIND_CHECKS` has no check for `SECURITY_PATCH`. So `tests/verify/test_dependency_kinds.py` fails 2 tests, and CI would be red.

## The question

May I make these edits once W-592's PR is on `main`? That is: merge `origin/main`, then edit `conveyor.py`, `kind_of_work.py`, `record/bodies.py`, `record/samples.py`, and `change_manager/page_text.py` as above.

- Please resume me when W-592 has merged, with your answer on the designs in (1) and (2).
- Or tell me a different shape. For example, keep the advisory out of the stored version, and give the kind check the range some other way.

## Two test edits outside my listed areas

My change forced two test edits under `tests/`, which the handoff doesn't list. Both are one line:

- `tests/orchestrator/propose/fact/test_rule_30.py` gains a case for the new `NotBuilt` member.
- `tests/instance/run/test_runner.py` now counts 6 registry requests in place of 3, since each pass also reads advisories.
