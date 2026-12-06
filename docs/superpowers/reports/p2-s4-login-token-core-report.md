Outcome: done

# Report: the login token check's shared core, and a sign-in check for Change Manager (step 5, piece e2b0)

Worker W-456. Branch `hq/p2-s4-login-token-core`, from `origin/main` at `f5bbcdf`. `origin/main` hadn't moved
when I merged it before the final push.

## What I built

- **One core, one decode.** `login_tokens.py` has a private `_SharedChecks` class. It holds the keys
  fetch, the key choice by key id, and the one `jwt.decode` call, with an optional `subject`.
  `REQUIRED_CLAIMS`, `LEEWAY_SECONDS`, `ALGORITHMS`, the `require` list, and `strict_aud` are unchanged
  and stay in one call. The core gives back the decoded claims, or raises a private `_Refused` (holding a
  `Refusal`) or `_CouldntCheck`. It scrubs the token from a couldn't-check reason in one place
  (`_SharedChecks.claims`), so `_couldnt_check` is gone and its scrub is reused there.
- **Judging the parts is shared too.** The constructor checks are module functions: `_judged_addresses`,
  `_judge_text`, and `_judge_outbound`. Each constructor calls them in its own order, so
  `LoginTokenChecker` still judges issuer, keys address, audience, login, outbound guard, and person, in
  that order.
- **`LoginTokenChecker` behaves as before.** Its constructor, `check`, `TokenAnswer`, `Checked`,
  `Refusal`, `Part`, `CheckerRefusedError`, and every refusal text are unchanged. No member was added. No
  existing assertion changed.
- **`SignInTokenChecker(issuer=, keys_address=, audience=, outbound=)`** has no login and no person. It
  doesn't subclass `LoginTokenChecker`, and `LoginTokenChecker` doesn't subclass it.
  `check(token, *, nonce)` works as follows:
  1. It raises `TypeError` for a token that isn't a `SecretValue`.
  2. It raises `ValueError` for a bad given nonce. The error text is fixed, and the error has no
     `__context__`.
  3. It runs the core with no subject. The core's `NOT_THE_LOGIN` maps to `NAMES_NO_LOGIN`, because
     with no subject the core refuses only a missing or non-text `sub`.
  4. It checks, in this order: a text, non-blank `sub`, or `NAMES_NO_LOGIN`; then a text `nonce` whose
     UTF-8 bytes `hmac.compare_digest` finds equal, or `NOT_THIS_SIGN_IN`; then `type(exp) is int`, or
     `Refusal.OUT_OF_ITS_TIME`.
- **`SignedIn`, `SignInRefusal` (exactly two members), and `SignInAnswer`** follow choice 5, with
  `__post_init__` invariants in `TokenAnswer`'s style and a `__bool__` that raises.
- **The module docstring** describes the sign-in check. It also says the one exception to "no claim
  leaves": the signed-in expiry, given unchanged, which the leeway lets be up to `LEEWAY_SECONDS` in the
  past, with no cap applied.
- **The only new import** is `hmac`, plus `Any` from `typing`. There's no new `sds` import.

## Tests and checks run

**Pinning tests, green at the base.** I ran them against the unmodified `login_tokens.py`, before any
code change:

- `test_a_token_that_fails_two_checks_gets_one_pinned_refusal` has 7 cases: wrong `aud` and wrong
  `sub`; expired and another audience; wrong issuer and wrong `sub`; expired and wrong `sub`; no `aud`
  and no `sub`; no `iss` and no `exp`; and no `sub` and no `exp`. Result at the base (commit `46a08ce`):
  `7 passed`.
- `test_a_checker_given_two_bad_parts_refuses_the_one_judged_first` has 4 cases: bad login with a bad
  guard gives `LOGIN`; bad audience with a bad login gives `AUDIENCE`; bad keys address with a bad
  audience gives `KEYS_ADDRESS`; bad guard with a bad person gives the guard's text and no part. I ran
  these against the base `login_tokens.py`, with conftest's new import set aside for the run. Together
  with the first group: `11 passed`.

Both groups stay green after the split.

**New tests, shown failing first.** I committed `test_sign_in_tokens.py` and the new rule 23 and rule 30
functions in `cdcd543`, before the code. I ran only `test_sign_in_tokens.py` at that commit. It failed
with `ImportError: cannot import name 'SignInTokenChecker'`, raised while loading the conftest. That
conftest import stops every test in `tests/identity_and_secrets/` at `cdcd543`, the new rule 23 and rule
30 functions included, but I didn't run those two files on their own there.

**The sign-in order.** `test_a_blank_subject_is_judged_before_the_nonce` was added after the reviews.
It's a blank `sub` with another nonce, expecting `NAMES_NO_LOGIN`. I swapped the `sub` and `nonce` blocks
in `SignInTokenChecker.check`, and the run gave `1 failed, 107 passed`. With the file put back (and its
stale `__pycache__` entry cleared) it gave `108 passed`. The earlier missing-`sub` test couldn't show this
order, because the core refuses a missing `sub` first.

**No existing test line removed.** `git diff origin/main...HEAD -- tests/identity_and_secrets | grep
'^-[^-]'` lists five lines: three import lines that were extended, and two docstring lines that were
extended. No assertion and no conftest fixture changed.

**After the code.** `pytest tests/identity_and_secrets` gave `1023 passed`.

**`make check`.** I ran `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_456 make check` on the
final tree:

- `lint`, `format`, and `types`: passed (565 Python files).
- `tests: passed (7648 tests collected, 7648 passed …)`. The base count is 7,503, which I read from
  main's CI run `47596858153` at `f5bbcdf` (`tests: passed (7503 tests collected, 7503 passed`). The
  145 new tests are 108 in `test_sign_in_tokens.py`, 11 pinning tests, 12 for rule 23, and 14 for rule
  30.
- `recorded failures: 0 failed`
- `areas: passed (566 files of code)`
- `words: passed (574 files)`
- `secrets: passed (682 files, and 1253 versions of files and 129 commits)`
- `secret files: passed (3 patterns of secret files)`
- `all checks: passed`

I ran it once without `SDS_TEST_DATABASE`, and only the record tests errored in setup for want of the
variable. I created the database `sds_test_hq_w_456`, following earlier workers' naming.

**CI.** PR #94, run `47601942497`, job "make check": pass in 8m11s, on `e0898a5`, the last commit
with any change other than these CI lines. The lines from its log:

- `tests: passed (7648 tests collected, 7648 passed …)`
- `recorded failures: 0 failed`
- `areas: passed (566 files of code)`
- `words: passed (574 files)`
- `secrets: passed (682 files, and 1254 versions of files and 131 commits)`
- `secret files: passed (3 patterns of secret files)`
- `all checks: passed`

The commit after `e0898a5` changes only these CI lines in the report, and it gets its own CI run on
the PR.

**Reviews.**

- `code-standards risk`: `high-risk`, matching auth and secrets on `login_tokens.py` and the tests.
Both reviews ran at `38c5ebe`, before the sign-in order test was added (that change is a test only).

- `/code-review` (high) gave 5 findings:
  - Fixed: the docstring didn't state the expiry's leeway or the missing cap.
  - Fixed: `test_rule_23.py`'s docstring didn't mention the sign-in part.
  - Left, reported under Concerns: the instance checker still accepts a float `exp` (pre-existing;
    choice 2 forbids the change).
  - Left, reported under Concerns: no lifetime cap (#29 follow-up 3).
  - Left: `SignInAnswer` and `TokenAnswer` repeat each other. HQ's choices 2 and 5 fix both types, so
    sharing them would change `TokenAnswer`.
- `vendor-review`, directory `/tmp/w456-vendor-review.f4FGvZ`: "Review complete: 2 of 2 seats
  succeeded; agy off by configuration". Claude approved with 0 findings, and Codex approved with 0
  findings, with 0 dropped. `findings.json` lists no findings, so there was nothing to reproduce. agy was off by configuration, not failed. **Approved.**

## Files changed

- `src/sds/identity_and_secrets/login_tokens.py`
- `tests/identity_and_secrets/conftest.py`: additions only. They add the `NONCE` constant, the
  `sign_in_checker` fixture, and `SignInTokenChecker` to an import line.
- `tests/identity_and_secrets/test_login_tokens.py`: new functions only.
- `tests/identity_and_secrets/test_rule_23.py`: new functions, plus imports and a sentence added to the
  module docstring.
- `tests/identity_and_secrets/test_rule_30.py`: new functions, plus imports and the module docstring's
  first sentence widened.
- `tests/identity_and_secrets/test_sign_in_tokens.py`: new.
- `docs/superpowers/reports/p2-s4-login-token-core-report.md`: this report.

## Self-review

- The refusal order can't drift, because both entry points share the one `jwt.decode` call. The pinning
  tests prove this for the instance checker, and `test_a_shared_check_refuses_as_the_instances_checker_does`
  compares the two checkers on 15 tokens.
- A `bool` `exp` is refused by the library as expired (`int(True)` is 1) before the sign-in's type check
  runs. A float `exp` reaches the type check and is refused there. Both give `OUT_OF_ITS_TIME`, as choice
  4 asks.
- The nonce never enters the core, so no couldn't-check reason can hold it. The given nonce's
  `ValueError` is raised outside any `except` block, so it has no `__context__` carrying the value. A test
  asserts this.

**Small choices I made:**

- A given nonce that can't be UTF-8 (a lone surrogate) raises the same `ValueError`. A claimed nonce like
  that is refused as `NOT_THIS_SIGN_IN`, with no error.
- The given nonce must be exactly `str` (`type(...) is str`), the same test as the claims.
- The `ValueError` text is "the nonce is UTF-8 text, not blank, with no space around it".
- `SignInAnswer` also refuses a non-`None` `refusal` or `expires_at` of the wrong type on any answer.

## Concerns

- **The instance checker accepts a float `exp`, as before.** The sign-in check refuses it. Choice 2 keeps
  `LoginTokenChecker` unchanged, so the two differ on this one claim. This is pre-existing (rule 30), and
  a candidate follow-up.
- **`expires_at` has no upper bound, and can be up to 30 seconds in the past.** The docstring states
  both. e2b or e2c must cap a session's length (#29 follow-up 3).
- **`SignInAnswer` repeats `TokenAnswer`'s invariants**, by design under choices 2 and 5.
- **An `exp` that isn't a number is decided in the core, before choice 4's `exp` step.** A text `exp`
  (`"tomorrow"`) is refused as `NOT_A_TOKEN`, as the instance checker refuses it. A list `exp` (`[1]`)
  gives couldn't check ("the check raised TypeError"), because the library raises a `TypeError` that's
  outside its token errors. Both checkers behave the same way, so I made no code change. Refusing such an
  `exp` as `OUT_OF_ITS_TIME` would be a candidate follow-up for both.
- I found no disagreement between the handoff's rules and this repository's `CLAUDE.md` or code. The
  standards section covered every concern this change touches.

## Rules followed

- **1, 2, 7, 8 (Decide).** These don't apply: the change checks a token. It makes no change to a
  member's app, approves nothing, and sets no directive.
- **31.** The sign-in check proves the token came from the login service, for this Change Manager and
  this sign-in, and it names no actor. The instance checker still names only a person (`TokenAnswer`'s
  invariant is unchanged). Nothing records an approval here.
- **4, 5, 6.** These don't apply: no entry point, stage, or flow changed.
- **21.** No waiting was added. The keys fetch keeps `KEYS_TIMEOUT_SECONDS` through the outbound guard,
  and a check can be run again without harm, because it holds no state.
- **30.** The login service's reply (the token) is checked before use: signature, issuer, audience,
  expiry, `sub` shape, `nonce` equality, and a whole-number `exp`. The published keys are checked as
  before. New rule tests: `test_rule_30_a_nonce_claim_not_this_sign_ins_is_refused`,
  `…_a_subject_that_isnt_text_naming_a_login_is_refused`, `…_an_expiry_that_isnt_a_whole_number_is_refused`,
  and `…_a_good_reply_gives_the_expiry_as_a_whole_number`.
- **9, 10, 16, 27, 34, 36.** These don't apply: no Verify, Release, or rollback path changed. Every
  existing test still passes unchanged (rule 9's spirit: nothing that worked before is broken).
- **11, 28.** These don't apply: nothing is recorded.
- **12, 18.** These don't apply: no secret store or hosting credential is involved.
- **19.** This doesn't apply: nothing reaches from an app to an instance.
- **23.** The token stays a `SecretValue`. No answer, reason, error, or `repr` holds the token, its parts,
  the nonce (given or claimed), or `sub`. New rule tests use run-time markers: no answer shows them
  (each case with its expected answer), couldn't check shows none of them, a check that errors shows
  none, a bad nonce's error shows none and has no context, a token given as text isn't repeated, and the
  token and nonce are never sent.
- **24.** This doesn't apply: no exposure handling.
- **26.** The sign-in check takes only the guard and the three parts it needs, with no login and no
  person. Its permit allows one GET to the keys address.
- **14, 15, 33.** These don't apply: no setting, instance process, or pin changed. No dependency was
  added.
- **35.** This doesn't apply: there's no act to stop.

## Build qualities

1. **One home per fact.** The address, key, decode, and scrub logic lives once, in the core and the
   judging functions. The sign-in check reuses `Refusal`'s members, not copies of their texts.
2. **Three answers.** The sign-in check gives signed in, refused, or couldn't check. Keys that can't be
   fetched or used never give signed in.
3. **One job per part.** Judging, the shared checks, and each entry point are separate and short.
4. **A stated contract.** `SignInAnswer`'s `__post_init__` enforces its contract, and tests check it.
5. **Tests that run.** All 145 new tests ran in `make check`.
6. **Nothing dead.** `_couldnt_check` and `LoginTokenChecker._verified` were removed, and their work moved
   to the core.
7. **The docstring says what the code does.** It covers the sign-in check, the expiry exception, the
   leeway, and the missing cap.
8. **Checked by a machine.** The rule 23 and rule 30 tests run in `make check`.

## Standards followed

- **Code Brain 5 (BLOCK).** Nothing logs. No answer, reason, error, or `repr` holds the token, the
  nonce, or a claim other than `expires_at`, and the rule 23 tests prove it.
- **Code Brain 4 (BLOCK).** Every `except` gives a refusal or couldn't check, or re-raises the private
  signal, each with a "Not swallowed" comment. `_utf8` gives `None`, and each caller refuses it.
- **Code Brain 3 (BLOCK).** This doesn't apply: no log line was added.
- **Code Brain 8 (WARN).** Each reason is fixed text, with an error's type at most. The guard's reason
  is unchanged, and the core scrubs the token from it.
- **The `auth` road.** The checks match the `sso-integration` skill's ID-token checks (signature, issuer,
  audience, and expiry) plus `nonce`, against the test login service (D-133 B).
- **`linting-formatting`, `ci-gate`, and `testing-strategy`.** Ruff lint and format and the type checks
  pass in `make check`. There's no suppression comment. Tests were written before the code.
