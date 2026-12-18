Outcome: done

# O1 carried to main: onboarding's approval, with readiness's types in one home

Replaces #279.

## What I built

- **Merge.** Branch `hq/p2-o1-carry` starts at `origin/main` (`81430dd`, #280). I merged
  `origin/hq/p2-o1-onboarding-approval` (`07ee2de`, W-639's three commits) into it as a merge commit
  (`775222a`). The only conflict was the docstring in `src/sds/members_and_directives/__init__.py`.
  I kept both sides: the "takes in" paragraph names the readiness checks and then the onboarding
  proposed, and the "gives out" paragraph names the hand-add refusal for a footprint the client
  hasn't approved, the readiness checks' output, and the proposal's encoding and fingerprint.
- **One home (`a1a6cad`).** `onboarding_proposal.py` no longer defines `AddedBy`, `Missing`, or a
  per-feature `Readiness`. It imports `ReadyFor`, `Missing`, and `Readiness` from `readiness.py`.
  It now gives out:
  - two aliases: `FeatureMissing = tuple[ReadyFor, Missing]` and
    `FeatureAnswer = tuple[ReadyFor, Answer]`;
  - `proposed_of(readiness)`, which takes those parts from a `readiness.Readiness`;
  - `content_of`, `missing_content`, and `answer_content`, which give the stored content;
  - `encoding_of` and `fingerprint_of_content`, unchanged.
  - The record's `OnboardingProposed` holds those pairs. `OnboardingProposed.of(onboarded, readiness)`
    builds a proposal straight from a `Readiness`.
  - `bodies.py` reads each stored feature back as a `ReadyFor`.
  - `samples.py` builds its sample proposal from a `Readiness`.
- **The stored shape keeps its keys.** It's `{footprint, missing: [{feature, missing, added_by}],
  readiness: [{feature, answer}]}`, and `feature` is now `ReadyFor`'s value. Change Manager and the
  instance's read work on that content as it is stored, so their code didn't change.
- **One small addition to `readiness.py`.** `Missing` now refuses blank text and an `added_by` that
  isn't an `AddedBy`. The removed proposal `Missing` used to check this when a stored entry was read
  back.

## Checks run

- I ran the touched areas' tests: `tests/members_and_directives tests/record tests/change_manager
  tests/instance/web`. 2296 passed, and 1167 errored. Every error was `SDS_TEST_DATABASE isn't
  set`: this machine has no test database, as earlier reports found, so CI runs the database tests.
- I ran `make check`'s other checks one at a time (lint, format, types, areas, words, secrets,
  secret files, pins, image pins, exception text, secret names). All passed.
- `code-standards risk`: normal.
- New test: `tests/members_and_directives/onboarding/test_onboarding_proposal.py`. It builds a
  proposal from a `Readiness`, checks that its fingerprint is the same each time it's built, and
  checks that the encoding names each feature by `ReadyFor`'s value and each missing item with its
  feature and who adds it.
- New case in the record's tests: a feature that isn't a `ReadyFor` is refused.
- `test_rule_23`: `ReadyFor`'s values are now enumeration values, so I added them to its fixed set.
- CI on PR #282: `make check` passed, and the three image builds passed (run 50374513448), with the database and end-to-end tests included.

## Concerns

- What couldn't be read (`Unread`) is not part of the proposal. That matches #279, where the client
  approves the answer for each feature and what's missing. Adding `Unread` would change what the
  client sees and approves, so I didn't.
- `page_text.ADDED_BY_TEXT` keys its plain words by `AddedBy`'s values as literal strings. This was
  already so in #279. Change Manager reads only the stored content, so I left it alone.

## Calls

- I kept the record entry's fields as (feature, item) pairs instead of a whole `Readiness`. A
  `FeatureReadiness` that couldn't be checked needs its `Unread` items, which the proposal doesn't
  store, so a whole `Readiness` can't be rebuilt from the record.
- `OnboardingProposed.of` takes a `Readiness` in place of the earlier `missing=`/`readiness=`
  arguments. This is the simplest join the handoff offered.

## Rules followed

- 1, 7: unchanged from #279. Only the client's answer approves an onboarding.
- 31: the approval is still tied to the fingerprint of the exact content. The content is still one
  fixed encoding, and a new test proves the fingerprint is the same each time it's built.
- 2, 5, 6, 8, 21: no change to the flow, stages, or limits.
- 11: the proposal is still the Warden's, and the answer is a person's at the client.
- 28: entries are still only added.
- 30: a stored feature must be a `ReadyFor` value. Blank missing text is refused.
- 12, 19, 23, 24, 26, 14, 15, 33, 35: not touched. No secret, access, or instance change.
- Build quality 1: `readiness.py` is the one home of the features, what's missing, who adds it,
  and a feature's readiness.
- Build quality 6: the duplicate types are removed.
- Build quality 7: the docstrings say what the code does.

## Standards followed

- Code Brain 3, 4, 5: no logging was added and no exception is swallowed. Nothing logs secrets.
- Infra Brain 2, 591-593, and the BWS standards: no secret, `.env` file, or token was touched or
  committed.
- Memory: I ran only the touched areas' tests locally. CI runs the full suite.
