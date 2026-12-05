Outcome: done

# Report: the secret store module asks the landlord for a short-lived GitHub token (p2-s4-landlord-github-token, W-448)

Branch `hq/p2-s4-landlord-github-token`, from `origin/main` at `374452b`. `origin/main` was still at
`374452b` when I merged it before the push, so the merge brought in nothing.

## What I built

One new file, `src/sds/identity_and_secrets/landlord.py`, about 290 lines. I didn't split it: it reads
in one sitting.

- **The contract, stated once** (choice 7): the module docstring and these constants:
  - `GITHUB_TOKEN_PATH`, the path (`/v1/github-token`).
  - `RESOURCE`, the request's one key, and `RESOURCE_NAME`, the name's shape (a lowercase DNS label).
  - `TOKEN_STATUS`, `TOKEN`, `REPOSITORY`, and `EXPIRES_AT`, the token reply.
  - `REFUSED_STATUS` and `REFUSED_KEY`, the refusal reply.
  - `Refusal`, the closed set of reasons: `not_on_the_list` and `not_a_name`.
  - `TOKEN_CHARACTERS` and `LONGEST_TOKEN` (255), the token's shape.
  - `LONGEST_LIFETIME`, 65 minutes.

  The tests' stand-in landlord imports these and holds no second copy.
- **`PlacedCredential`** (choice 2): a `Protocol` with one method, `read() -> object`.
  - The method answers with a `CredentialAnswer`: the value (a `SecretValue`), not there, or couldn't
    check.
  - I reused `Read` from `store.py`. I didn't reuse `StoreAnswer`, because it needs a secret's name and
    this credential has none (D-126). `CredentialAnswer` is `StoreAnswer` without the name, and it has
    the same checks.
  - Anything that isn't a `CredentialAnswer`, or a `read` that raises, gives couldn't check.
- **`LandlordCaller(host, credential, outbound, *, timeout)`** (choice 3):
  - It checks the host as `AlertSender` does, that the credential source has a callable `read`, that
    `outbound` is an `Outbound`, and the timeout through `seconds`.
  - `__repr__` shows the host only.
  - Its one public method is `github_token(resource, expected, now)`. Order of work:
    1. Check `expected` (non-empty text) and `now` (a `datetime` with a zone). Either one wrong raises
       `ValueError`: that's the caller's own mistake.
    2. Refuse a name of the wrong shape as `not_a_name`. Nothing is read and nothing is sent.
    3. Read the placed credential, once for this ask.
    4. Send one `POST` through the guard, with `permit_for(host)` (only that method, host, and path).
       The credential is only the guard's `credential`, so it goes into Authorization alone. The body
       is `{"resource": name}`.
    5. Check the reply whole (rule 30) and answer.
- **`GitHubTokenAnswer`** with `GitHubToken` (`A_TOKEN`, `REFUSED`, `COULDNT_CHECK`). Each answer holds
  only what its kind gives, and `__bool__` raises on both.
- **The area statement:** one added sentence in `identity_and_secrets/__init__.py`. It says the store
  module calls the landlord, is the only part with the landlord credential, and what it gives out. I
  exported nothing: the file has no exports.

### Small choices I made

- **A key given twice** in a reply couldn't check: `object_pairs_hook` refuses it, and I count it as
  "another key".
- **The token's characters:** printable ASCII with no space (`[\x21-\x7e]+`), as well as non-empty and
  at most 255 characters. The token goes into a header later, and GitHub says to allow up to 255.
- **Expiry bounds:** an expiry exactly `LONGEST_LIFETIME` after `now` is taken. "Further than" the
  longest lifetime gives couldn't check.
- **The credential source's reason isn't passed on.** A couldn't check from the source gives the fixed
  text "the landlord credential couldn't be read".
- **Reason text:** every reason is fixed text, a status number, a type name, or the guard's own text.
  None quotes the reply's text. Each reason is still scrubbed of the credential, and of the token once
  one is parsed (choice 6).
- **A redirect** is couldn't check, through the guard's `NoAnswer`.

## Tests and checks run

The tests were committed first (`9db7660`), before the code (`a9c13a7`). There are 156 new tests in
`tests/identity_and_secrets/landlord/`:

| File | What it proves |
|---|---|
| `conftest.py` | The stand-in landlord (under the real `Outbound`), the placed credential, and made-up values joined when the tests run. |
| `test_github_token.py` (70) | A token, and the request's shape. Both refusals, with `not_a_name` sending and reading nothing. Couldn't check for the credential not there, couldn't be read, raising, or not an answer; no answer; the guard refusing (a body holding the credential, and a credential no header can hold); ten unnamed statuses; and a redirect. Also the constructor's checks, `expected` and `now` checks, and the answer type's invariants. |
| `test_rule_21.py` (4) | Two asks give two POSTs, each answered from its own reply. The source is read once for each ask. An ask after no answer is sent again. The caller holds only its five attributes and no `SecretValue`. |
| `test_rule_23.py` (13) | The credential goes only in Authorization. Neither value shows in an answer, reason, or `repr`, including when seven replies echo both back, and when the source's reason or exception holds the value. |
| `test_rule_25.py` (11) | Each ask is one POST to the one path on its host, and the permit refuses every other method, host, and path. |
| `test_rule_26.py` (4) | No file in `src/sds` outside `identity_and_secrets/` names `PlacedCredential` (by import, by name, or through a module attribute). A planted-file test proves the scan finds each kind. The caller offers only `github_token`. The answer's public fields are its six, and none gives the credential. |
| `test_rule_30.py` (54) | Each reply check: not a JSON object, an extra key, a missing key, a key given twice, a token that isn't one, a token past 255 and at 255, the wrong repository, an expiry at, before, or past the lifetime (and at its edge), another zone, an expiry that isn't a zoned time, a 403 other than the one refusal, and the one refusal. |

These are the checks I ran:

- `uv run pytest tests/identity_and_secrets`: 787 passed.
- `uv run pyright` on the changed files: 0 errors. `ruff check` and `ruff format --check`: clean.
- `make check` with no test database: lint, format, types, areas, words, secrets, and secret files
  passed, and `recorded failures: 0 failed`. Only the PostgreSQL tests couldn't run there. The final run
  with my test database is under "Final check".

### Final check

`SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_448 make check`, on the final tree after the
report commit. The result is in the PR description, and in CI's log once the PR's run finishes.

## Files changed

- `src/sds/identity_and_secrets/landlord.py` (new)
- `src/sds/identity_and_secrets/__init__.py` (one sentence)
- `tests/identity_and_secrets/landlord/conftest.py`, `test_github_token.py`, `test_rule_21.py`,
  `test_rule_23.py`, `test_rule_25.py`, `test_rule_26.py`, and `test_rule_30.py` (new)
- This report

## Self-review

- **`/code-review` (high)** gave six nits:
  - Exact repository comparison, which doesn't ignore letter case. Kept: choice 3 says to compare
    exactly.
  - `expected` checked as text only, not as `owner/name`. Kept: choice 3 leaves the shape to the
    GitHub module's `Repository`.
  - The rule 26 scan only looks for the name `PlacedCredential`. Kept: choice 8 says that's what it
    proves. A part outside the area that builds its own source isn't caught; see the concerns.
  - The rule 21 test only checked values directly in `vars(caller)`. Fixed: it now pins the caller's
    attribute names as well.
  - `placed.value is None` can't be true. Kept: it narrows the type for pyright.
  - `HEADERS` is a mutable module dict. Kept: it matches the alert sender's pattern.
- **`code-standards risk`:** `high-risk`, secrets and auth, in every changed file.
- **`vendor-review`** in `/tmp/w448-vendor2-5Mbr`: Claude approved and Codex approved, with 0 findings
  and 0 dropped. agy is off by configuration. The first run, in `/tmp/w448-vendor-EIIP`, stopped with
  "the diff changed during the review": I fixed a type error in a test mid-run. I ran it again on the
  committed tree.

## Concerns

- **The handoff's test list disagrees with choices 4 and 5.** The list says "each of the landlord's two
  reasons", but choice 4 says the landlord has one refusal (`not_on_the_list`), and `not_a_name` is the
  caller's own. I built to the numbered choices. A 403 naming `not_a_name` is couldn't check
  (`test_rule_30_a_403_other_than_the_one_refusal_couldnt_check`). The refused-answer tests cover both
  reasons, one from the landlord and one from the caller.
- **The test list says "past one hour", and the bound is 65 minutes.** I test at the constant's edge,
  and at one second, one hour, and a year past it.
- **Rule 26 reaches only as far as choice 8.** The scan proves no other part names `PlacedCredential`.
  It doesn't stop another part from building a `LandlordCaller` with its own `read()` source. The
  wiring piece that builds the caller is where that closes.
- **Standards:** none of the handoff's standards conflicts with a rule. No concern came up that the
  standards section doesn't cover.

## Rules followed

- **5** (the flow runs one way): doesn't apply. No stage is touched.
- **6** (every stage is accounted for): doesn't apply. No stage or record is touched.
- **9** (a breaking change can be rolled back): doesn't apply. No candidate or rollout is touched.
- **10** (two acceptances): doesn't apply. No acceptance is touched.
- **11** (the record names who acted): doesn't apply. Nothing is added to the record.
- **12** (an instance holds only its own client's secrets): waits for step 6; no test, as the handoff
  says. The landlord's list and the expected-repository check keep the token to the client's own
  repositories.
- **14** (instances differ only in settings and secrets): waits for step 6; no test. No client-specific
  code.
- **15** (one repeatable process creates an instance): waits for step 6; no test. Where the host and the
  credential come from is left to the wiring piece.
- **16** (SDS checks a step done by hand): doesn't apply. No step is done by hand.
- **18** (no instance holds the full hosting credential): waits for step 6; no test. The caller holds
  only the landlord credential, and gets a short-lived token for one named repository.
- **19** (a member's app can't reach its instance): waits for step 6; no test. Nothing is exposed.
- **21** (work never waits silently; a retry is safe): `test_rule_21.py`. A timeout gives couldn't
  check with no answer, never a hang (the guard's timeout). Asking again sends a new POST and gets a new
  token. The credential is read at each ask.
- **23** (a secret goes from the store to the thing that uses it): `test_rule_23.py`. Also,
  `test_rule_26.py` checks that no answer field gives the credential.
- **25** (a module acts only on what its piece of work names): `test_rule_25.py`.
- **26** (each part has only the access its job needs): `test_rule_26.py`, as choice 8 asks. The
  concern above names its edge.
- **27** (Release puts live the candidate Verify checked): doesn't apply. No candidate is touched.
- **28** (SDS only adds to the record): doesn't apply. Nothing touches the record.
- **30** (everything from outside is checked before it's used): `test_rule_30.py`, one test for each
  check in choice 5. The guard-refusal and status tests are in `test_github_token.py`.
- **33** (everything an instance runs is pinned): doesn't apply. No dependency was added, and
  `uv.lock` is unchanged.
- **34** (Make can't change what Verify checks): doesn't apply. No Make or Verify code is touched.
- **35** (the Warden's stop outranks everything): doesn't apply. The caller makes no stage move. The
  stage that later uses the token is the one that answers to the stop.
- **36** (a rolled-back change is held): doesn't apply. No rollback is touched.

## Build qualities

1. **Every fact has one home:** the contract lives in `landlord.py`, and the stand-in imports it. The
   host shape is `outbound.HOST`, and the timeout check is `seconds`.
2. **"Couldn't check" is never "fine":** a token, refused, and couldn't check are separate answers,
   and both enums raise on `bool`.
3. **One part does one job:** the caller does one ask, in one file.
4. **Parts talk through a stated contract, and something checks it:** the caller checks every reply
   against the contract. The stand-in answers from the same constants. The landlord's own repository is
   checked against it later (plan step 4, item 6).
5. **Tests prove behavior, and they run:** 156 tests, all collected and passing.
6. **Nothing dead stays:** no unused code. The one unreachable-looking clause (`placed.value is None`)
   narrows the type.
7. **A document says what the code does:** the module docstring is the contract, and the area statement
   has its sentence.
8. **A standard that matters is checked by a machine:** rules 21, 23, 25, 26, and 30 are rule tests.

## Standards followed

- **Code Brain 5 (BLOCK, no secrets logged or echoed):** nothing logs. The credential goes only in the
  Authorization header. Every reason is fixed text and is scrubbed. `test_rule_23.py` holds this.
- **Code Brain 4 (BLOCK, no swallowed exception):** every `except` becomes an answer by name, with a
  comment saying why it isn't swallowed. These are the source's exception, the guard's `Refused`,
  `ValueError`, and `NoAnswer`, the JSON parse errors, and `fromisoformat`'s `ValueError`.
- **Code Brain 3 (BLOCK, structured JSON logs):** no log line was added.
- **Code Brain 8 (WARN, no internals in an answer):** an exception gives only its type's name.
- **Lesson 6 (no credential in a URL):** the URL holds only the host and path.
  `test_rule_23_the_credential_goes_only_in_the_authorization_header` checks it.
- **Road `secrets-handling`:** no secret is in a file, a log, or a command line. Test values are
  made-up text joined when the tests run, and the secrets check passed.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff and pyright are clean, and
  `make check` is the gate. The tests were written before the code, with one behavior each.
