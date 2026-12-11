Outcome: done

# Report: the two fingerprinted encodings move onto the one compact JSON home (W-510)

PR: AlobarQuest/sds#150 (not merged). Branch `hq/p2-s4-json-home-fingerprinted`, based on `origin/main`
`761d431`.

## What I built

- `src/sds/propose/proposal_version.py`: `encoding_of` returns `compact_text(ordered)`. `import json` is
  removed because nothing else in the file used it. The module docstring that states the encoding gets
  one clause: "as `compact_text` writes it".
- `src/sds/make/candidate.py`: `Candidate.encoding` returns `compact_text(in_order.content())`.
  `import json` is removed, and the docstring gets the same one clause.
- `src/sds/checks/json_text.py`: only the docstrings change. The module docstring now also says this is
  the text a fingerprint is taken of (a proposal version's encoding and a candidate's), and that because
  the record names those fingerprints, the text never changes by a byte. `compact_text`'s docstring
  says the same in short form. Its code is unchanged byte for byte, and it still imports nothing from SDS.
- Pin tests (added; no existing test changed):
  - `tests/propose/test_fingerprint.py::test_a_fixed_version_s_fingerprint_never_moves` builds a fixed
    `ProposalVersion` explicitly rather than from `record.samples`, so a change to the samples can't move
    the pin. It has non-ASCII in several parts, a kind, and a dependency.
  - `tests/make/test_rule_27.py::test_rule_27_a_fixed_candidate_s_fingerprint_never_moves` uses non-ASCII
    in an item and gives the statement out of order.
- Home test: the new file `tests/checks/test_json_text_home.py` holds three tests.
  - Two spy tests. Each replaces `compact_text` in `propose.proposal_version` or `make.candidate` with a
    spy, then asserts that the encoding is written through the spy and equals `compact_text` of the
    content.
  - One AST scan, mirroring `test_json_object_home.py`'s approach. It walks every file under `src/sds/`
    and asserts that the only calls passing `separators=(",", ":")` are in `checks/json_text.py` and
    `propose/size_limit.py`. The latter is named in the test, with the reason: a length count of a list,
    not a mapping.

## Pinned fingerprints

Both were computed at `761d431` on the unchanged code, then pinned:

- Proposal version: `a819b804c0a7e6f75d99279d8a0e7ffb26ec60dfb4bce8240332ab1d73bd76c8`
- Candidate: `b38b731cb8899a11498f123a80c4bbb2e39eba5649e7757db91fcf01192176df`

**On the unchanged code, both pin tests passed:** 45 passed in `tests/propose/test_fingerprint.py` and
`tests/make/test_rule_27.py`. The new home test failed there first (5 failed, before I trimmed one test,
see below). After the change, `tests/checks tests/propose tests/make` gave 501 passed, and both pins held.

## Tests and checks run

- `uv run pytest tests/propose/test_fingerprint.py tests/make/test_rule_27.py` on the unchanged code:
  45 passed.
- The home test on the unchanged code: failed, as it should.
- After the change, `pytest tests/checks/test_json_text_home.py tests/checks/test_json_text.py
  tests/propose tests/make`: 501 passed.
- `ruff check src tests`: all checks passed.
- Local `make check` with `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_510`:
  - Passed: lint, format, types, areas, words, secrets, secret files, pins, and exception text.
    Recorded failures: 0.
  - Tests: 10786 collected, which is 761d431's 10,781 plus the 5 I added.
  - The tests failed locally only for the environment reason given under Concerns: Postgres refuses the
    test-made roles. `test_the_clean_tree_is_passed` also failed because the tree wasn't committed yet.
  - The light-load test, `tests/change_manager/test_light_settings_and_application.py`, passed.
- `code-standards risk --repo .`: `normal`, so `vendor-review` wasn't required.
- `/code-review` (medium) found one nit: a trailing blank line in the new test file, which `ruff format`
  would change. I fixed it.

## Proof

CI run `48689984084` ran on `6e59c45`, the code commit, and its conclusion was `success`:

- `tests: passed (10786 tests collected, 10786 passed: ...)`. That is 761d431's 10,781 plus the 5 added
  tests: 1 pin, 1 rule-27 pin, and 3 home tests.
- `recorded failures: 0 failed`
- `words: passed (818 files)`
- `exception text: passed (809 files of Python)`
- `all checks: passed`

The pushes after that one add only this report. The first of them, run `48691136806`, ended as
`failure` three seconds after it started. The job ran no steps, so no step was the failure, and
`gh run rerun` refused to rerun it. That is a runner fault, not the code: the diff from `6e59c45` is
this file alone. The next push, run `48691259905`, failed the same way: no steps, after 2 seconds. W-509's branch
(`hq/p2-s4-release-deploy-join`, run `48691266029`) failed the same way in the same minute, so the
fault is repo-wide in Actions (likely minutes or runners), not this branch. The token can't read the
check run's annotations (HTTP 403), so I can't name the cause. I stopped retrying. The proof of the
code is run `48689984084` above. Before merging, HQ should get one green run on PR #150's head once
Actions runs jobs again.

## Files changed

- `src/sds/propose/proposal_version.py`
- `src/sds/make/candidate.py`
- `src/sds/checks/json_text.py` (docstrings only)
- `tests/propose/test_fingerprint.py` (one import name added to an existing import line, plus one test)
- `tests/make/test_rule_27.py` (one test)
- `tests/checks/test_json_text_home.py` (new)
- This report

## Self-review

- The encoded text is the same: `json.dumps` keyword order doesn't affect output, and the flags are
  identical (`separators=(",", ":")`, `ensure_ascii=False`, `allow_nan=False`). The pins prove it.
- No import cycle. `checks/json_text.py` imports only `json` and `collections.abc`, and the light-load
  test passes.
- Small choices I made:
  - I dropped a fourth test I first wrote, which asserted that the two modules don't import `json`. It
    would block a legitimate later use of `json` in those files, and the separators scan already catches
    a copy of the compact form.
  - The pins use explicit content, not `record.samples.VERSION`.
  - `ProposalVersion` was added to the existing import line in `test_fingerprint.py`. This is an addition,
    not a change to any assertion.
- The spy tests patch the module attribute, so they would fail if either module went back to its own
  `json.dumps`.

## Concerns

- **CI runs on this repo end with no steps** since about 01:33 UTC on 2026-12-11 (see Proof).
  PR #150's head commit, which adds only the report, has no green run yet.

- **Local Postgres can't run the record tests.** `tests/record/conftest.py` creates owner and running
  roles and connects as them over TCP with no password. This server's `pg_hba` trusts only `devon` on
  host lines and requires `scram-sha-256` for every other role. So every test that connects as a
  test-made role fails locally with `fe_sendauth: no password supplied`. This isn't related to the
  change, and CI's Postgres runs them. The handoff's "your user needs no password" holds for `devon`
  only. I left `pg_hba` alone because it is outside this worktree.
- A Fingerprint prints as `sha256:<hex>`. The pinned values above are the bare hex the `Fingerprint`
  holds.

## Rules followed

- **27** (Release puts live the exact candidate Verify checked, matched by fingerprint): the candidate's
  encoding, and so its fingerprint, is unchanged and pinned by
  `test_rule_27_a_fixed_candidate_s_fingerprint_never_moves`.
- **31** (an approval is tied to the fingerprint of the exact thing approved): the proposal version's
  encoding is unchanged and pinned, so every approval the record names still matches.
- **5, 6, 21, 28, 35** (the flow runs one way; every stage accounted for; nothing waits silently; the
  record only grows; the Warden's stop): no flow, stage, record write, or stop behavior changes.
- **1, 2, 7, 8** (decisions, directives, house rules, and who approves): Decide's logic isn't touched.
- **9, 10, 16, 34, 36** (Verify and Release acceptance, checked hand steps, Make can't change Verify,
  holds): no Verify or Release logic changes. `release/` wasn't touched; W-509 owns it.
- **11** (the record names who acted): nothing that records an actor changes.
- **23, 24** (secrets): no secret is handled, and no log line is added.
- **30** (outside input is checked before use): no read of outside input changes.
- **18, 37** (the hosting credential and a model's budget): not touched.

## Build qualities

1. **Every fact has one home:** the compact JSON form now lives only in `compact_text`. The two copies
   are gone, and the home test guards that.
2. **"Couldn't check" is never "fine":** no check's answers change.
3. **One part does one job:** each encoding method is now one line over the home.
4. **Parts talk through a stated contract:** `compact_text(Mapping) -> str` is unchanged. The spy and
   pin tests check how both callers use it.
5. **Tests prove behavior, and they run:** the pins assert exact SHA-256 values, the spies assert the
   call, and all of them ran.
6. **Nothing dead stays:** both unused `import json` lines are removed.
7. **A document says what the code does:** the docstrings now name `compact_text`, and the home's
   docstring says that fingerprints depend on it.
8. **A standard that matters is checked by a machine:** the AST scan stops a new copy of the compact form.

## Standards followed

- Code Brain 5 (no secrets or bodies logged): no log line is added.
- Code Brain 4 (never swallow an exception): nothing new is caught. `compact_text`'s `ValueError` still
  reaches the callers as it did.
- Code Brain 3 (structured JSON logs): no log line is added.
- Code Brain 8 (no internals in an answer): no answer or error text changes.
- Roads `linting-formatting`, `ci-gate`, and `testing-strategy`: ruff lint and format pass, the
  `make check` gate runs in CI, and the tests were written before the code they guard, with the pins
  proven on the old code.
- No branch reads an exception's text, and no dependency is added.

## Merge

`origin/main` was still `761d431` at the final fetch, so there was nothing new to merge. The branch is
based on `761d431`.
