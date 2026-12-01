Outcome: done

# Report: members and directives

Branch `hq/p2-s4-members-and-directives`, PR [AlobarQuest/sds#6](https://github.com/AlobarQuest/sds/pull/6), not merged.

## What I built

The members and directives foundation, in `src/sds/members_and_directives/` and `tests/members_and_directives/` only. It's pure Python and the standard
library: no database, HTTP, file, or environment read, and no dependency added.

| File | What it holds | Model sentence it rests on |
|---|---|---|
| `people.py` | `Client` (a name and one identification method, held as given), `Member` (a name and one `Client`), and `Portfolio` (one client's members; another client's member is refused by name) | "People and roles"; glossary: client, member, portfolio |
| `declared.py` | `Declared`: a list where code declares each feature or kind of change once, by name. A second declaration of a name, or a lookup of a name not declared, is refused by name | "Code declares a feature; one name is declared once" (handoff point 2); kinds of change are "like features" |
| `features.py` | `Service` (Run, Update, Change) and `Feature` (a name, one service, mandatory or not). No product feature is declared | "Services, features, and boxes" |
| `grants.py` | `Grant(member, feature name, declared features)`. Both refusals, mandatory and not declared, are on its one construction path | "Decisions made in advance": a grant is a ticket to an optional feature |
| `directives.py` | `KindOfChange` and `Directive(member, kind name, declared kinds)`. A directive for a kind not declared is refused by name | "Decisions made in advance": a directive approves a kind of change |
| `house_rules.py` | `HOUSE_RULES`: the seven house rules by number and text, their one home in code, each saying whether it can be turned off (only 4 and 5). `TurnedOff(member, number)` refuses any other number, and anything that isn't a house rule number | "Decisions made in advance": the house rules |
| `coverage.py` | `what_covers(member, kind, known) -> WhatCovers`, with its own three answers in `Coverage`: covered, not covered, couldn't check. `Known` holds the member's directives, the kinds of change each house rule covers, and the house rules turned off, each read whole or `Unread(reason)` | Rules 1, 2, 8, and 31 |
| `__init__.py` | The area's statement: what it takes in and gives out, for what this piece builds | "How the code is grouped" |

How `what_covers` answers:

1. It raises `TypeError` if the act itself isn't a `Member` and a `KindOfChange`, or `known` isn't a `Known`. These are the caller's own question, not data read
   from storage.
2. It gives couldn't check, with a reason, if any part of what's known is `Unread`, isn't the shape of what's known, or holds an entry for another member. A
   house-rule list missing any of the seven numbers is a shorter list, so it's couldn't check too.
3. Otherwise it gives covered, naming each directive whose kind is the act's kind exactly and each house rule (not turned off) whose given kinds hold it,
   directives first, then house rules by number.
4. Otherwise it gives not covered, with a reason naming the kind and the member.

`Coverage` and `WhatCovers` refuse to be read as true or false, as `sds.checks.result.Answer` does. `WhatCovers` refuses covered without naming a directive or
house rule, and refuses a reason on covered; not covered and couldn't check need a reason and name nothing.

### Small choices I made

- **An own three-answer type.** `sds.checks.result.Result` gives passed no reason and can't name what covers, and not covered isn't failed (rule 2 calls it a
  normal answer). So `coverage.py` states `Coverage` (covered, not covered, couldn't check) and `WhatCovers`.
- **Any unread part gives couldn't check,** even when a part that reads would cover the act. For example, an unreadable list of turned-off house rules makes a
  covering directive's answer couldn't check. The consequence: the work waits until every part reads. I chose the plain reading of "what can't be read gives
  couldn't check".
- **What belongs to another member gives couldn't check,** not not covered, and isn't ignored. It means the part was read wrong. This is this piece's answer to
  ARCH-012 (see the following section). The `Known` docstring states it.
- **Everything that covers is named,** directives first, then house rules by number, so the record can say which machine approvals applied.
- **A directive and a grant are built from a name and the declared list,** with `InitVar`, so the declared check can't be skipped. The cost:
  `dataclasses.replace` doesn't work on either. Nothing copies them.
- **Kinds of change use the same `Declared` list as features,** and a directive for an undeclared kind is refused. The handoff didn't ask for that refusal; it's
  the consumer that gives the kinds list a use.
- **A directive, a grant, and a turned-off house rule each belong to one member.** The model says a directive is "the client's" and doesn't say whether
  one can cover a whole portfolio. The consequences: a directive for every member of a portfolio is stated once for each member, and a sibling member's
  directive in what's known gives couldn't check.
- **A client's identification method is one opaque string.** The identity foundation says what a method is.
- **No version 1 fields:** no owner text, working copy, machine-local flag, or retired state. A member leaving is deferred until after Phase 2.
- **A reason names the part and a type, never a value's text,** following `orchestrator/stop.py`. `Unread`'s reason is the caller's, and its docstring says
  it's shown, so it holds no secret.

## Tests and checks run

| Check | Result |
|---|---|
| `make check` (local, final commit `d7dab85`) | `lint`, `format`, `types`, `tests`, and `areas` passed; `all checks: passed` |
| Collected tests | 861 before, 976 after (115 in `tests/members_and_directives/`) |
| CI on PR #6 | Passed: `all checks: passed`, on the branch merged with `main` (see "CI" at the end of this report) |
| `code-standards risk --repo .` | `normal`, so no vendor review |
| `/code-review` (medium) | Five nits. Three fixed: the strict reading is stated in `Known`, and `Declared.named` and `Portfolio` refuse unhashable input with `ValueError`. Two left: `replace` on `Directive` and `Grant` (nothing copies them), and validation inside `HouseRule` (the rule 8 tests hold the constant) |

The rule tests and the ordinary tests were written before the code, and the first run failed on import, because the area had no code. Three tests went in
with the code they test, during the review fixes: `test_rule_2_an_unread_part_says_why`, `test_what_is_not_a_name_is_refused`, and the `["app-a"]` case of
`test_a_portfolio_holds_only_members`.

### Five mutations

I ran each first at `3e5a854` (112 tests), then again at `b99b1f4`, whose code is the final code (115 tests), each in a throwaway copy made by
`git archive` with its own `uv sync --frozen` (`/tmp/w362-mut.zgo2` and `/tmp/w362-mut2.K8bq`). The clean copy passed 115 of 115. Failures at `b99b1f4`:
mutation 1, 22; mutation 2, 2; mutation 3, 2; mutation 4, 1; mutation 5, 1.

| # | Mutation | Tests that failed |
|---|---|---|
| 1 | Couldn't check becomes not covered (`coverage.py`) | `test_rule_2_a_grant_is_not_a_directive`, `test_rule_2_a_part_that_cannot_be_read_gives_couldnt_check[*]`, `test_rule_2_a_shorter_list_of_house_rules_gives_couldnt_check[*]`, and others |
| 2 | House rule 6 can be turned off (`house_rules.py`) | `test_rule_8_only_house_rules_4_and_5_can_be_turned_off`, `test_rule_8_turning_off_any_other_house_rule_is_refused[6]` |
| 3 | A directive covers a kind it doesn't name, by a shared prefix (`coverage.py`) | `test_rule_1_a_directive_covers_no_kind_it_does_not_name`, `test_rule_1_a_directive_covers_only_its_exact_name` |
| 4 | A grant for a mandatory feature is accepted (`grants.py`) | `test_a_grant_for_a_mandatory_feature_is_refused_by_name` |
| 5 | Another client's member joins a portfolio (`people.py`) | `test_rule_7_another_clients_member_is_never_in_a_portfolio` |

## Files changed

- `src/sds/members_and_directives/__init__.py` (statement only)
- `src/sds/members_and_directives/coverage.py`, `declared.py`, `directives.py`, `features.py`, `grants.py`, `house_rules.py`, `people.py`
- `tests/members_and_directives/conftest.py`, `test_declared.py`, `test_directives.py`, `test_features.py`, `test_grants.py`, `test_people.py`,
  `test_rule_1.py`, `test_rule_2.py`, `test_rule_7.py`, `test_rule_8.py`, `test_rule_31.py`
- This report.

No other area, `Makefile`, workflow, `README.md`, `CLAUDE.md`, `PROJECT.md`, `pyproject.toml`, or `uv.lock` was touched.

## Self-review

- Every part is small: the longest file, `coverage.py`, is about 140 lines, and each reader in it does one part.
- Couldn't check can't become either other answer: `WhatCovers` refuses the mix, and mutation 1 shows the tests catch it.
- The house rules' text has its home in `house_rules.py`. No test copies the text; the tests hold the numbers and which can be turned off.
- `Coverage` is a second three-valued enum beside `sds.checks.result.Answer`. They hold different facts (whether something covers an act, compared with
  whether a check passed), so it isn't a copy under build quality 1.
- The glossary's words are used throughout: client, member, portfolio, feature, grant, directive, house rule, kind of change, service. None of the "Don't use
  these words" appear in identifiers, comments, or tests.

## Version 1 lessons

Read at orchestrator `6d63d245`, intent-packages `c2de7e7`, and change-manager `703d1a7`. No version 1 code was moved.

| Row | Lesson | What this piece does |
|---|---|---|
| ORC-002 (grant-check) | One grant word answered for every kind of work, and didn't know a mandatory feature needs no grant | A grant is only for an optional feature, refused for a mandatory one; what covers an act asks about directives and house rules, never grants |
| ORC-008 (member-populations) | Lists derived from the member record, leaving retired members out | Not built: a member leaving is deferred. A portfolio is one client's members |
| ORC-009 (member-record-reads) | Owner as free text, working copies, seven fixed services | A member belongs to a typed `Client`; services are three; no working-copy fields |
| ORC-012 (members-client) | Any partial answer is unreadable, never a shorter list; one "grant" covered two of the model's words | `Unread`, and a missing house-rule number, give couldn't check. Grant and directive are separate types, and a grant in the directives gives couldn't check |
| ORC-017 (rotation-grant-read) | Three answers already; an empty record is unread | Three answers kept. An empty directive list is a real answer here, because `Known` marks an unread part explicitly; the storage reader decides what an empty read means |
| PKG-001 (approval-policy-data) | One policy file mixed client decisions, App Wardens' decisions, and values | Directives (the client's) and house rules (App Wardens') are separate types; values are left to settings |
| PKG-002 (member-record-reader) | An unreadable record refuses and is never a shorter list | Kept as the `Unread` contract in `Known` |
| CMR-006 (policy-approval) | Approved by App Wardens' own pinned list, trusting the proposer's facts | What covers an act names the directive or house rule, so the record can say it's a machine's approval from applying it (rule 31) |

Findings:

- **ARCH-003** (a client's approver is `devon` in code): this piece rules out the part it touches. No person's name is in the code: a client is data, and a
  directive is the client's, tied to the client's member. Who may set a directive and how the approver is proven are left for the identity and secrets
  foundation and Change Manager, so the rest of ARCH-003 isn't ruled out here.
- **ARCH-012** (nothing keeps two clients apart): ruled out for this area. A member belongs to one typed client, a portfolio refuses another client's member,
  and a directive or a turned-off house rule for any other member never covers; it gives couldn't check. Storage isn't built here, so the same separation in
  the record is for that piece.

Detail rules, from `findings/rules-sort.md`:

| Rule | Source | Kept, later, or dropped | Why |
|---|---|---|---|
| 1 | ADR-0001; OA-02 and others: a write-once authority envelope per task, and admission reads the member record's grant | Later piece, the orchestrator and Make | The envelope is the contract between launch and the runner. This piece gives the answer admission asks (`what_covers`), and it reads a directive or a house rule, not a grant |
| 27 | OA-56: a person decides at the rotation proposal's version; SDS's own lane credentials' first version is approved by policy | Later piece, house rules 1 and 2's behavior | Which kinds of change each house rule covers is passed in, not written here. This piece holds that a house rule's coverage names it |
| 69 | ADR-0033: a producer pushes a proposal version straight to the package repository's `main` | Dropped | Version 1's proposal repository isn't in the model; a proposal and its history are the record |
| 76 | ADR-0038: the orchestrator merges update-bot PRs; the inert lane has no change record or pace | Later piece, Release and the update directive | It's about how a routine update lands. Here a routine dependency update is a directive's kind of change, held as data |
| 281 | D-59: a consumers file with no `rotated_by_sds` row passes the membership check | Later piece, identity and secrets | It's about what grants rotation in the secret inventory, which this piece doesn't build |

## Concerns

- **Rule tests that can't pass yet.** I wrote none. Each of the following is a test this area can't hold yet, with the area that holds it:
  - `test_rule_1_a_person_approves_what_nothing_covers`: Decide and Change Manager.
  - `test_rule_2_work_nothing_covers_waits_and_raises_an_alert`: the orchestrator and the alert path.
  - `test_rule_7_only_the_client_sets_a_directive`: identity and secrets, and Change Manager (it needs a proven identity).
  - `test_rule_8_each_house_rule_does_what_it_says`: each house rule's own piece, with its values from the settings piece.
  - `test_rule_31_a_machine_approval_is_recorded_as_a_machines`: the record and Decide.
  - `test_rule_31_an_approval_is_tied_to_a_proven_identity_and_a_fingerprint`: identity and secrets, and the record.
- **Strict couldn't check.** Any unread part, or any entry for another member, gives couldn't check, even where a readable directive would cover the act. If
  HQ wants a directive to cover while the house-rule switches are unread, that's a change to this contract.
- **The house rules' text has two homes:** the model and `house_rules.py`. The handoff asked for the code's home; a check that the two match would need the
  model in this repository, which it isn't.
- **Standards not covered by the handoff:** none found.
- **No disagreement** between a rule in the handoff and this repository's `CLAUDE.md` or existing code.

## Rules followed

| Rule | How this change meets it, or why it doesn't apply |
|---|---|
| 1 | Held: an act nothing covers isn't covered, and a directive covers only the kind it names exactly (`test_rule_1.py`). Left: explicit approval by a person is Decide's and Change Manager's |
| 2 | Held: not covered is an answer with a reason, not an error; a house rule covers the kinds it's given; a house rule turned off covers nothing; a grant isn't a directive; an unread part or a shorter list gives couldn't check, never covered or not covered (`test_rule_2.py`). Left: waiting and raising an alert are the orchestrator's and the alert path's |
| 7 | Held: another client's directive, or another member's, never covers; another member's switch never turns off a house rule here; a portfolio refuses another client's member (`test_rule_7.py`). Left: who may set a directive needs a proven identity, which is the identity and secrets foundation's and Change Manager's |
| 8 | Held: there are seven house rules, each with its number and text; only 4 and 5 can be turned off, and an off for any other, or for anything that isn't a house rule, is refused; a house rule covers every member without a directive (`test_rule_8.py`). Left: each house rule's behavior and its values, for later pieces and the settings piece |
| 31 | Held: a covered answer names each directive and house rule that covers the act, by the directive itself or the house rule's number, and can't be made without naming one (`test_rule_31.py`). Left: an approval's proven identity, its fingerprint, and recording it as a machine's are the record's and Decide's |
| 5 | Doesn't apply: this piece moves no work |
| 6 | Doesn't apply: this piece writes no stage's record |
| 21 | Doesn't apply: nothing here waits. `what_covers` is pure, so running it again does no harm |
| 30 | Met in part: what's known, which arrives from storage, is checked for shape and member before it's used, and anything else gives couldn't check |
| 11 | Doesn't apply: this piece writes no record entry. A covered answer names what covered it, for the entry that will |
| 28 | Doesn't apply: no record is written |
| 23 | Met: no secret is held. Reasons name parts and types, not values |
| 24 | Doesn't apply: house rule 1's behavior is a later piece |
| 20 | Doesn't apply: no setting is declared or read |
| 32 | No setting is declared, as the handoff says. What this area holds for it: an unread list of turned-off house rules gives couldn't check, never a narrower or wider answer, and an off can't reach house rules 1, 2, 3, 6, or 7, so no switch widens what turning off allows |
| 35 | Doesn't apply: the Warden's stop is in the orchestrator's contract |

Build qualities: one home for each fact (house rules in `house_rules.py`; the declare-once rule in `Declared`); three answers, never mixed; small parts; a
stated contract in `__init__.py`, `Known`, and `WhatCovers`, held by the tests; tests that run and fail under mutation; nothing dead; documents that match the
code; and `make check` passes.

## Standards followed

| Standard | How the change meets it |
|---|---|
| Code Brain 4 (BLOCK): never swallow an exception | `what_covers` catches only its own `_CantRead`, turns it into couldn't check with the error's text as the reason, and says so in a comment |
| Code Brain 5 (BLOCK): never log secrets | No logging. Reasons name parts and types, never values |
| Code Brain 3 (BLOCK): structured logs | No logging added, as the handoff says |
| Code Brain 6 (WARN): no bare `print()` | None |
| Code Brain 68 (WARN): one question per predicate, refuse the unmatched case | Each reader asks one thing at a time and refuses what doesn't match; `WhatCovers` refuses each wrong mix |
| Infra Brain 2, 591, 592, 593 (BLOCK): no secret in a tracked file | None held |
| Infra Brain 211 (BLOCK): default branch `main` | The PR targets `main` |
| Roads `linting-formatting`, `ci-gate`, `testing-strategy` | Ruff lint and format and Pyright pass in `make check`; tests are behavioral and mutation-checked; CI runs `make check` |
| Not applicable: Infra Brain 1, 3 to 6, 212, 1032 | Nothing deploys, builds an image, migrates, or holds a credential |

## CI

PR #6's `Check` workflow passed on the final code commit, `d7dab85` (run 46535988281), and on the report commit, `b99b1f4` (run 46537218050, `words: passed
(108 files)`, so the report passes the words check too). Each ended `all checks: passed`. Each ran on the branch merged with `main`, which had gained
PR #3 (the check for words SDS doesn't use) and PR #4 (settings) since I branched, so it collected 1,536 tests, of which 115 are this area's. The words
check passed on this area's code. The branch has no conflicts with `main`.
