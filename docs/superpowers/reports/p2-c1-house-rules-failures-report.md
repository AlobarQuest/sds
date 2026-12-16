Outcome: done

# C1 part 2: house rules 3 and 6 held by named tests; the failing-test list made honest

Branch `hq/p2-c1-house-rules-failures`, with `origin/main` `130b124` merged in. 17,975 tests collected.

## What I built

- `tests/watch_and_report/test_house_rule_3.py`: three tests on the conveyor with Watch and report's own stage.
  - A live release that fails its health read gets a rollback that names the merged commit and the commit before it, then the revert's deploy and a `Held` on the revert commit. Later steps ask no station, add nothing, and never move the work.
  - A release that passes its health read is neither rolled back nor held.
  - A failed release that changed a setting is held with nothing rolled back.
- `tests/watch_and_report/test_house_rule_6.py`: eight endings of failed work, each run to the end on the conveyor. After each one, the branches deleted are exactly the round branches SDS wrote, and nothing else was acted on (no merge, no deploy). The endings are: refused at Decide; a failed round followed by the client not accepting; a moved base (proposal out of date); the Warden's close at Make, Verify, or Release; the client's cancel at Make or Verify. One more test covers a round branch that someone else moved: it is left alone.
- Rule 4: one new passing test in `tests/orchestrator/test_rule_4.py`. It runs Intake's real stage, and work whose record holds no first entry from a door never leaves Intake.
- Rule 13: a new passing test in `tests/orchestrator/test_rule_13.py`: a call to a model that holds a secret's shape never reaches the model. A new failing test in `tests/orchestrator/make_for_a_change/test_rule_13.py`: Make for a change asks a model, and nothing the model is given holds a secret's shape.
- Rule 37: a new failing test in `tests/orchestrator/make_for_a_change/test_rule_37.py`: when the model never finishes the change, Make asks exactly the budget's attempts, each told the cost left (100, then 99), and the work then stops with no further ask.
- Rule 33: a new failing test in `tests/identity_and_secrets/landlord/image/test_rule_33.py`: `images/landlord/Dockerfile` exists, and the image pins check passes over it.
- Three `[[failure]]` entries in `recorded_failures.toml`. One shared fixture, `making_a_change`, in `tests/orchestrator/make_for_a_change/conftest.py`. No code under `src/` changed apart from the toml.
- A fix to the cut-down copy in `tests/checks/test_make_check.py`, plus one new proof of it, with `README.md` updated. The copy kept a listed test's area conftests but not the conftests those import from other areas. So a recorded failure in `instance`, `make`, or `orchestrator` couldn't be collected there, and `tests` answered failed in CI's first run. The list had no entries before this change, so the gap never showed. The copy now also keeps, until nothing more is added, each `conftest.py` above a kept file and each one a kept file imports.

## Verdicts

- **Rule 4: whole.** Proven by the existing first-move test plus the new Intake test.
- **Rule 13: part recorded failing.** The Bitwarden module holding its token and the conveyor's refusal are proven. Make for a change's model (B1) isn't built: recorded with `step = 4`, `area = "Make"`.
- **Rule 33: part recorded failing.** Python pins, image and action pins, and the start ask's digest are proven. The landlord's image (R3b) isn't built: recorded with `step = 4`, `area = "The landlord"`.
- **Rule 37: part recorded failing.** The conveyor enforcing attempts and cost, the lift, the retry, and a rebuild are proven, and the settings exist. Make for a change's model calls under the budget (B1) aren't built: recorded with `step = 4`, `area = "Make"`.
- **House rules 3 and 6: whole**, by the tests above.

## Checks

- CI `make check` on `1f660f2`: `all checks: passed`, tests passed (17,975 collected, 17,972 passed), and `recorded failures: 3 failed` with each test and its fix listed (run 49684685841).
- Ruff check and format: passed. Pyright, areas, words, secrets, secret files, pins, image pins, exception text: passed (`make check` run locally).
- Locally, before the merge: everything outside the database passed (15,836). Only the three recorded tests failed, each in its call, and `make check` printed `recorded failures: 3 failed` with each fix.
- 481 tests errored in setup locally because `SDS_TEST_DATABASE` isn't set and I have no Postgres credentials here. CI provides that database; it is the judge.
- `code-standards risk`: high-risk, matched only by the path `tests/identity_and_secrets/` (secrets rule). `/code-review` (medium) gave three nits: one fixed, two explained under concerns.
- `vendor-review` (Claude and Codex; agy off by configuration): Claude approved with no findings, and Codex kept two. Both were fair and are fixed. Rule 37's test was loose: it now requires exactly the budget's attempts and the stop. Rule 13's test read the ask's `repr`: it now reads the ask and what's passed with it. Neither could be reproduced as a failure, because Make for a change isn't built.

## Concerns

- Rule 13's and 37's Make tests fail now because Make raises `NotAnUpdateError`, not on their own assertions. B1's worker should confirm each test then fails or passes on what it asserts, and may need to adapt the fixture's stations to B1's model station contract. Rule 13's test needs one more check from B1: that the model is never given the vendor credential its model station holds (D-170). Codex's review raised this, and no secret reaches Make today.
- Rule 33 also needs the landlord's server to start a launch only by digest (R3b). I didn't write that test: its interface doesn't exist, and `src/sds/landlord/` is another worker's. Its docstring also says "what makes a version reviewed" isn't held. The handoff doesn't name that gap.
- Once `images/landlord` exists, rule 33's new test overlaps the image pins test (review nit). I kept it because the existence check is the part that fails today.

## Calls

- Both house rule tests sit in `tests/watch_and_report/`: that stage carries the rollback, the hold, and the branch deletes. The tests reuse the orchestrator's `Watching` fixtures, as `test_rule_36.py` does.
- Rule 33's test sits in Identity and secrets, beside the start ask's part, and its entry names "The landlord" (an area since #231), whose R3b fixes it. A test file under `tests/landlord/` was another worker's ground, and `tests/instance/` can't hold a recorded failure: its `web/conftest.py` loads the record's conftest by path, which the copy doesn't follow (`README.md` now says so).
- The two Make-for-a-change tests sit in `tests/orchestrator/`, whose conftests stay inside the copy, and run Make's real stage. Their entries name Make, the area that fixes them.
- For rules 4 and 13, the built parts no rule test covered got passing rule tests, not only a mention in the report. The handoff gives me those files.
- Rule 13's failing test checks with the secret-shape screen (`kinds_in`), because no member secret reaches Make today.

## Rules followed

- 4: proven at the conveyor and through Intake's real stage.
- 5: the house-rule tests show held and failed work never moves back to an earlier stage.
- 6: house rule 6's test runs every ending to Watch and report's line on the conveyor.
- 9, 36: house rule 3's test shows a failed live release is reverted, held, and never finishes.
- 10, 16, 18, 19, 24, 26, 14, 15: not touched by these tests.
- 11, 28: the tests only add records through the flow; nothing is edited.
- 13: a conveyor part passing, and Make for a change's part recorded failing.
- 21: no waits added; the held step repeats without harm.
- 22, 34, 35: unchanged; no model decides anything in these tests.
- 23, 30: secret samples come only from `secret_samples`; no secret is written.
- 25: house rule 6's test checks that deletes touch only the round branches SDS wrote.
- 27: unchanged.
- 33: the landlord's image part is recorded failing.
- 37: Make for a change's part is recorded failing.

## Build qualities

1. One fixture home (`making_a_change`); the endings reuse the existing helpers. 2. Recorded failures are reported as failed, never passed. 3, 4. Small tests through the stage contract. 5. Every test runs. 6. Nothing dead was added. 7. Docstrings say what each test proves. 8. Not applicable: no new check.

## Standards followed

- Code Brain 3, 4, 5: no logging or exception handling added; no secret echoed.
- Infra Brain 1, 5, 6, 3, 212: no image, deploy, migration, or domain changed.
- Infra Brain 2, 591–593, 1032: no secrets; the secrets check passed.
- Infra Brain 211: the PR targets `main`.
- Roads (linting, CI gate, testing): Ruff and Pyright pass, and the tests are behavioural.
