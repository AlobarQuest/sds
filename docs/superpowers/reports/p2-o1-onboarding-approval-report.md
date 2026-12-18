Outcome: done

# p2-o1 onboarding approval: report

## What changed
- **Record.** `OnboardingProposed` and `OnboardingAnswered` are new member entries (`record/onboarding_entries.py`). They are added through the record's one path and listed in `bodies.MEMBER_KINDS`. `Onboarded` and `OnboardingProposed` share a new `FootprintEntry` base. Each `kind` is a text column with its body in JSON, so no schema version was needed.
- **Approval check** (`record/onboarding_approval.py`). Inside the member's lock, after the repeat check, the member record refuses two things with `RefusedOnboardingError`: an answer to any onboarding but the one proposed last, and `Onboarded` before the client approved the onboarding proposed last, or with a different footprint. `onboarding_approval(record, member)` answers passed, failed, or couldn't check.
- **Instance.** `POST /answers` takes the onboarding answer, told from the others by `member` (`instance/web/onboarding_answer.py`). `GET /record` and the Warden's read both give `onboardings`. Intake has three new refusals: `NO_ONBOARDING`, `NOT_THE_ONBOARDING`, and `ANOTHER_ONBOARDING_ANSWER`.
- **Change Manager.** Home lists each onboarding. `GET /onboarding/{member}` shows the footprint in plain words, what's missing, and each feature's readiness, built from the content alone. `POST /onboarding/{member}/answer` reads again and sends only if the fingerprint matches. The Warden's page shows onboardings read only. The caller has a new `answer_onboarding`.
- **`onboard_by_hand` is kept**, because `docs/operations/dev-test-member.md` and `dev-coolify-run.md` still use it. The record now refuses it without the approval: exit code 2, with the log line "the client hasn't approved this footprint".
- **End-to-end:** the onboarding step adds the proposal and the client's approval before `Onboarded`.

## Entry and path contract (for the command piece)
To propose, build `OnboardingProposed.of(onboarding_from(file, client, warden, now), missing=(Missing(feature, what, AddedBy.ONBOARDING | AddedBy.OUTSIDE_SDS), …), readiness=(Readiness(feature, sds.checks.result.Answer), …))` and add it with `member_record.add`. The stored content is `{footprint, missing, readiness}`, as `members_and_directives/onboarding_proposal.py` states, and its fingerprint is `sha256(compact_text(content))`. The entry's name is that fingerprint: re-sending the same proposal by the same Warden adds nothing, and new content is a new entry. The client answers with `POST /answers {member, fingerprint: "sha256:<hex>", answer: approve|refuse, reason?}` and a bearer login token. The answer is stored as `OnboardingAnswered`, by the person the token names, named by that fingerprint. A refusal is final for that fingerprint. Before writing `Onboarded` from the same file, check that `onboarding_approval(member_record, member).answer is Answer.PASSED`; the record refuses it otherwise. `GET /record` replies with `onboardings: [{member, content, fingerprint, answer: null|{answer, reason, by}, may_answer}]`.

## Checks
- Non-test checks, run on their own: lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text, and secret names all passed.
- Tests in the touched areas (change_manager, instance, record, members_and_directives, intake, decide): 3,889 passed and 0 failed. 1,217 tests need `SDS_TEST_DATABASE` and erred at setup, because the local Postgres won't authenticate the roles the fixture makes. I briefly made and then dropped `sds_test_hq_w_639` to find that out. CI runs those tests, the new member-record conformance point on PostgreSQL, and the end-to-end test.
- New tests: 49 collected, plus one new conformance point that every member record runs.
- **CI `make check` passed on `3f84aae`, the full suite included.** The first CI run found one database test, `test_member_entries.py::test_entries_come_back_in_the_order_they_were_added`, that added `Onboarded` before its approval. It now adds the approval chain in order.
- `code-standards risk`: normal. `/code-review` (medium): six findings, handled under Concerns below.

## Concerns
- **Re-proposing earlier content.** Because a proposal's name is its fingerprint, proposing A, then B, then A again adds nothing the second time, so B stays the one proposed last. A footprint can't go back to earlier content without changing it. The command piece should say so to the Warden. A different Warden's name for the same content is a conflict, as with `Onboarded`.
- **One read for works and onboardings.** If a member's onboarding rows can't be read, the whole `GET /record` answers couldn't check, works included. `shown()` reads each listed member's entries, one query per member.
- **Model wording.** The model says Change Manager holds four instance paths. The onboarding answer rides the "add an answer" path, so that is still true.
- **Standards gap.** The standards in the handoff don't cover HTML escaping. I followed `pages.py`'s escaping.

## My calls
- Extended `POST /answers` rather than adding a sibling path, to keep the model's four paths.
- A proposal's entry name is its fingerprint, so a retry is safe (rule 21) and one answer goes with each fingerprint.
- `OnboardingProposed` is the Warden's, as `Onboarded` is.
- The light content module goes in `members_and_directives/onboarding_proposal.py`. Change Manager can't import `sds.record`, as `test_light_import` checks.
- Each missing item names a feature whose readiness is given, and each feature's readiness is given once.
- The read shows only each member's onboarding proposed last.

## For HQ
- No change is needed in the files other workers own (`modules/github`, `onboarding_file.py`, `footprint.py`, `dev-coolify-run.md`). Once the command exists, that runbook's `onboard_by_hand` step needs a proposal and the client's approval first.

## Rules followed
- 1, 2, 7: nothing is recorded as onboarded without the client's explicit approval, and the record itself refuses it.
- 5, 6: not touched. Onboarding sits beside the flow, and no stage changed.
- 8: no house rule changed.
- 11: the answer names the person the login check names. The proposal and `Onboarded` are the Warden's.
- 12, 19, 26: no new secret or access. Paths sit behind Change Manager's credential and the client's token.
- 14, 15, 33: one code path for every instance, and no new dependency.
- 21: re-sending an answer or a proposal adds nothing. Each answer is sent once.
- 23, 24: no token, reason, or value is logged or repeated. Entries pass the secret screen.
- 28: entries are only added, and a change is a new proposal.
- 30, 31: the token is checked first (D-106). The answer is tied to the fingerprint of the proposal made last, and a stale one is refused in the path and in the record's lock. Tests are in `tests/{record,instance/web/client_paths}/onboarding/test_rule_{7,30,31}.py`.
- 35: not touched.
- Build qualities: the onboarding content's shape has one home, the approval check gives three answers, `onboard_by_hand` is still in use, and the docstrings are updated.

## Standards followed
- Code Brain 3: logs stay structlog JSON on stdout, with one line for each answer.
- Code Brain 4: every `except` says why it doesn't swallow, and gives a named answer.
- Code Brain 5: no token, reason, or body is logged. Errors are named by type.
- Infra Brain 2, 591–593 and BWS: no secret is touched. The secret scan passed.
- Memory: I ran only the touched areas locally. CI runs the full suite.
