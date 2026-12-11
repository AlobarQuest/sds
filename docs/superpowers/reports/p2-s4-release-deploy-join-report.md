Outcome: done

# Report: Release deploys, then checks the running commit (p2-s4-release-deploy-join)

PR: AlobarQuest/sds#149, branch `hq/p2-s4-release-deploy-join`, from `origin/main` `aa23257`. `origin/main` `761d431`
(sds #148) was merged in before the final push.

## What I built

- **`src/sds/release/deploy.py` (new)** is the join (choice 1). `after_the_merge(given, part,
  member, commit)` gives back one call per run, always with the candidate's commit (choice 2):
  1. The head read (`head_call.ask(commit)`, module `"github"`). If the head is the candidate's
     commit, the deploy comes next. Any other head raises `NotBuiltError(HEAD_MOVED)` (D-147 is
     still open). It doesn't reuse `THE_DEFAULT_BRANCH_MOVED`.
  2. The deploy ask (`deploy_call.ask(part.app, commit)`, module `"secret-store"`). Started goes on
     to the read. Refused gives `Returned(STUCK, REFUSED_LINE, stuck_on=<the deploy reply's call
     name>)`. That line names the landlord, not GitHub.
  3. The running-commit read (`running_commit.ask(host, path)`). If it reports the candidate's
     commit, Release gives the done line `the candidate's commit <c> is on the default branch, and
     the app reports it running` (the tail is the constant `RUNNING`). If it reports another
     commit, Release asks a new read named `"<READ>, read N"`. That isn't a try, and nothing is
     raised.
  - When a module itself replies couldn't check, Release asks the same call again with the same
    ask, up to `TRIES` tries (`tried.asked_again`). After the last try it raises
    `CouldntCheckError` with that call's own reason: `HEAD_TRIES_USED`, `DEPLOY_TRIES_USED` or
    `READ_TRIES_USED`. Each reason names its module. `TRIES_USED` is still the write's.
  - A reply that isn't by the module itself raises `NotByTheModuleError` (rule 16).
    - A head reply about another commit, or one that can't be read, raises `CouldntCheckError` at
      once with the call module's fixed reason (rule 30).
    - A deploy reply about another app or commit, or one that can't be read, does the same.
    - So does a running-commit reply about another host or path, or one that can't be read.
  - `acted_on` is checked as choice 6 says. A started deploy must have acted on the member alone,
    and every other answer on nothing; anything else raises `ActedOnError`. The deploy may act on
    the work's member; the reads may act on nothing; no call may delete anything.
- **`src/sds/release/calls.py` (new)** has two parts:
  - `after_retries(given, name)` is the one home for the Warden's-retry suffix. It was the body of
    `_call_name`, and the write and all three new calls now use it (choice 5).
  - It also holds the four errors that a reply to any Release call can raise, moved out of
    `stage.py`: `NotByTheModuleError`, `CouldntCheckError`, `ActedOnError` and `NotBuiltError`.
    Each takes `of=` to say whose reply it is, and defaults to `"the write"`.
- **`src/sds/release/stage.py`**:
  - `_after_the_merge` now calls `deploy.after_the_merge` for a `Deploys` part.
  - `THE_DEPLOY` is gone.
  - `_call_name` uses `after_retries`.
  - The errors are imported from `calls`, so `from sds.release.stage import CouldntCheckError`
    and the other existing imports still work.
  - The docstring's deploy sentences are rewritten.

## Small choices I made (the model leaves them open)

1. **Errors moved to `calls.py`.** The handoff wants the new paths to raise `CouldntCheckError`
   and `NotBuiltError`, which lived in `stage.py`. `stage.py` imports `deploy.py`, so if
   `deploy.py` imported them back from `stage.py` the imports would form a cycle. Moving the
   classes to a third module avoids the cycle without a stop. The write's `CouldntCheckError`
   text is unchanged, and two existing tests pin it.
   - The texts of the write's `NotByTheModuleError` and `ActedOnError` are now general, for
     example "its module" in place of "the GitHub module". No test pinned them.
   - `NotBuiltError`'s text for the write is unchanged; only `THE_DEPLOY` used it.
   - This changes `stage.py` beyond `_after_the_merge`: the classes are taken out and imported
     back. It stays inside `src/sds/release/`, so it isn't a stop point.
2. **After the Warden's retry, the chain restarts at the write.** The handoff says every name
   takes the suffix exactly as `_call_name` gives `PUT`'s, so after a retry `merged_in_this_round`
   looks for the write under its suffixed name. That means the write is asked again first.
   - The write answers already there for a merge that landed. Then the head is read again, the
     deploy is asked again, and the reads start again, all under the suffix.
   - Reading the head again before any deploy keeps D-140's "asks only while the head is that
     commit" true after a stuck time.
   - So after the retry of a refused deploy, the new deploy call comes after `PUT, after the
     Warden's retry 1` and `the default branch's head, after the Warden's retry 1`. The tests
     assert that order.
   - `merged_in_this_round` is false between the retry and the asked-again write's reply. Before
     then the stage still asks only the write, so this round's chain is never left half-read.
   - If HQ wants the retry to skip the asked-again write, `_the_write` would have to find the
     write under an earlier suffix. That changes the write's code, which I don't own.
3. **Call names.**
   - Head: `head_call.ASKED` ("the default branch's head").
   - Deploy: `DEPLOY` = "the deploy of the member's app at the candidate's commit". `deploy_call`
     has no `ASKED` or `WHAT`.
   - Read: `READ` = "the commit the member's app reports it runs".
   - Read numbers come after the retry suffix (`"<READ>, after the Warden's retry 1, read 2"`) and
     before the try suffix (`", try 2"`).
   - The next read's number is found by walking reads 1, 2, … until one has no reply yet, or one
     isn't another commit. That equals one more than the count of replied reads under the current
     suffix.
4. **The module's own couldn't check, for the deploy and the read.** Both call modules return
   couldn't check, with a fixed reason, for every unreadable reply too. I count only the reasons
   `deploy_call.COULDNT_DEPLOY` and `running_commit.COULDNT_READ` as the module's own, which get
   asked again. Every other reason raises at once, as the put does for a reply it can't read.
   - This compares a field of a typed answer with a constant, not an exception's text, and the
     exception text check passes.
5. **Rule 23 and the read's ask.** The running-commit call's ask holds the host and path, because
   `running_commit.ask` is built that way and the module reads only what its work names (rule 25).
   No line, name, stuck reason or error holds the address; the rule 23 tests check each of these.

## Tests and checks

- New tests are in `tests/release/after_the_merge/deploys/`: 78 collected, all passing. The files
  are `conftest.py`, `test_the_stage.py`, `test_on_the_conveyor.py`, and rule files `test_rule_16`,
  `21`, `23`, `25`, `27` and `30`. They cover each item in the handoff's test list:
  - **Each branch:** every branch of choice 3, on the stage alone and on the conveyor.
  - **Couldn't check:** three tries with the same ask, then the call's own reason, for each call.
  - **Rule 16:** a person's or a stand-in's reply to each call is refused.
  - **Rule 30:** a reply about another app, commit, host or path is couldn't check.
  - **Rule 25:** a wrong `acted_on` is refused.
  - **Retries:** the Warden's retry of a refused deploy, and of a waiting read, asks under the
    suffix with fresh tries.
  - **Names:** no name repeats across head, deploy and eight reads, and `merged_in_this_round`
    stays true at every step.
  - **Rule 23:** nothing given back holds the address or the reply's text.
- The two pre-authorized pins were rewritten as tests of the new behavior. Their module docstrings
  were updated to match:
  - `test_on_the_conveyor.py::test_an_app_that_deploys_asks_for_the_default_branchs_head`
  - `test_what_release_gives_out.py::test_an_app_that_deploys_asks_for_the_head_about_the_candidates_commit`
- `uv run pytest tests/release tests/orchestrator`: all passed except one PostgreSQL test (see
  below). `tests/release` alone: 386 passed.
- `ruff check`, `ruff format --check` and `pyright` (0 errors) pass.
- In `make check`: lint, areas, words, secrets, secret files, pins and exception text pass, and
  recorded failures are 0.
  - **Local tests couldn't run against PostgreSQL.** This host's server (PostgreSQL 18) rejects the
    per-run roles that `tests/record/conftest.py` creates (`fe_sendauth: no password supplied`).
    `devon` itself connects. So the whole suite locally gave 9,829 passed, and 15 failed plus 1,005
    errors. Every failure and error is in a PostgreSQL-backed test or in `test_make_check`, and
    none is in an area this change touches.
  - CI's PostgreSQL service is the proof for those tests (see Proof).
- The local collected count is 10,849, which is 10,771 + 78.
- `/code-review` (medium) found three nits:
  - A deploy asked again could start twice. I added the D-140 and D-143 reason to the docstring:
    the same ask deploys the same commit.
  - `ActedOnError`'s text is now general. I kept it: the reason is fixed and holds no reply text.
  - Reads are unbounded. The handoff leaves pacing to the schedules piece, and Release's time
    limit raises the alert.
- `code-standards risk`: **normal**, so vendor-review wasn't required and didn't run.

## Proof

CI run **48687052050** (`Check`, on the pull request, for commit `5a98117`) passed. Its `make check` shows:

- `tests: passed (10849 tests collected, 10849 passed: …)`. That is 10,771 at `aa23257`, plus the
  78 tests added in `tests/release/after_the_merge/deploys/`. The two rewritten pins kept the same
  count.
- `recorded failures: 0 failed`
- `words: passed (827 files)`
- `exception text: passed (818 files of Python)`
- `all checks: passed`

**After merging `origin/main` (`761d431`, sds #148):** I merged it before the final push, as the
handoff asks. CI run **48691266029** on the merged head `d1f124c` failed in 2 seconds, with no
runner assigned and no steps run.
- `gh run rerun` answered "cannot be rerun; its workflow file may be broken".
- From about 01:33 UTC, every pull-request run in the repo failed the same way in 3–4 seconds,
  including another worker's `hq/p2-s4-json-home-fingerprinted`.
- The merge touched no workflow file.

So the merged head has no green CI run yet; it needs a CI run once Actions works again (concern 6).
On the merged tree, locally:
- `uv run pytest --collect-only` collects **10,859**, which is 10,781 at `761d431` plus the 78
  added.
- `make check`: lint, types, areas, words (828 files), secrets, secret files, pins and exception
  text (819 files) pass, and recorded failures are 0. Its tests step fails only on this host's
  PostgreSQL (concern 2).
- `tests/release`, `tests/orchestrator` and #148's new `test_the_body.py` pass, except the
  PostgreSQL-backed cases.

## Files changed

- `src/sds/release/deploy.py` (new), `src/sds/release/calls.py` (new), `src/sds/release/stage.py`
- `tests/release/after_the_merge/deploys/` (new: `conftest.py` and eight test files)
- `tests/release/after_the_merge/test_on_the_conveyor.py`,
  `tests/release/after_the_merge/test_what_release_gives_out.py`: the two pre-authorized pins only
- This report

No file outside `src/sds/release/` and `tests/release/` changed. No dependency was added, and
`tests/release/conftest.py` is untouched.

## Self-review

- One commit, the candidate's, is used throughout. The tests check this with the write's reply
  naming a later `TIP`.
- One call per run. Each call's name is unique in the round, which `_any_call_problems` would
  refuse otherwise.
- No new name reads as the write's: `merged_in_this_round` reads only the exact `PUT` name and its
  try names.
- No exception text is branched on. Each caught `CouldntCheck` is raised again by name, with a
  comment saying so (Code Brain 4).
- **Not written test-first.** The code in `deploy.py` was drafted before its tests in this
  session. The tests were then written against the handoff's list, not read off the code. The
  first runs found real gaps: the station default, and pyright errors in the tests.

## Concerns

1. **The write is asked again after the Warden's retry** (small choice 2). It is safe because the
   write answers already there. HQ may still prefer the retry to start at the head read.
2. **The local PostgreSQL setup doesn't match the tests.** The server is version 18 while the tests
   want 16, and it rejects the per-run roles without a password. The workers' database tests can't
   run on this host, so CI is the only proof for them.
3. **D-145 versus choice 4.** D-145 says a call that couldn't check after its tries "waits at
   Release and is raised as an alert". Choice 4, which I followed, raises `CouldntCheckError`, as
   the put already does. Each step after that raises `StageRaisedError` and adds nothing, so the
   work stays at Release and its time limit raises the alert. The record holds no line saying why.
4. **The read's ask holds the app's address** (small choice 5). The address isn't a secret, and
   rule 23 is met for everything else, but the handoff's wording "nothing Release gives back"
   would include the ask.
5. **Left out, by name, as the handoff says:**
   - the moved head (D-147)
   - wiring the `"secret-store"` and `"running-commit"` stations in `stations.py`
   - pacing of reads beyond one call per step
   - a statement's acts (D-121)
   - deleting the round's branch
   - the pull-request merge path
6. **CI on the merged head needs a run.** GitHub Actions was failing every pull-request run at
   start (see Proof). HQ should re-run the `Check` workflow on PR #149 before merging. The last
   green run, 48687052050, is the same change before #148 merged.

## Rules followed

- **5 (one way):** nothing returns to Decide. Another head is not built, by name, never "round
  again".
- **6 (every stage accounted for):** Release ends with the done line, a stuck entry, a call, or an
  error by name. It never ends silently.
- **9, 10, 34, 36:** this change doesn't touch them. Acceptance is still checked first, in
  `_the_write`.
- **11 (who acted):** each reply is read only when `by` is a module. The record's actors are
  unchanged.
- **12, 14, 15, 19, 26, 33:** no instance setup changed. The app is read from the instance's side
  through the existing call module (rule 19).
- **16:** a person's reply, or anyone's but the module's, to the head read, the deploy, or any read
  raises `NotByTheModuleError` (`test_rule_16.py`).
- **18:** the deploy goes only through the secret store module's landlord call, which acts on the
  work's member alone.
- **21:** the module's own couldn't check is asked again up to `TRIES` times, then raised. Another
  commit gives a new read, and the work stays under Release's time limit. A retry asks afresh
  (`test_rule_21.py`).
- **23:** no line, call name, stuck reason or error holds a reply's text, a refusal, or the app's
  address. The address is only in the read's own ask (`test_rule_23.py`; concern 4).
- **25:** `may_act_on` is `()` for the reads and `(member,)` for the deploy, `may_delete` is always
  `()`, and each reply's `acted_on` is checked (`test_rule_25.py`).
- **27:** the candidate's commit is used in every ask and in the done line, never the write's
  later commit (`test_rule_27.py`).
- **28:** only adds. Every try and every read is a new call name, and nothing is edited.
- **30:** every reply is read strictly by its call module. Anything about something not asked is
  couldn't check (`test_rule_30.py`).
- **35:** this change doesn't touch the Warden's stop. The conveyor checks it before any stage runs.

## Build qualities

1. **One home for each fact:** the retry suffix lives in `calls.after_retries`. The errors live in
   `calls.py`. Each module, ask and reply shape comes from its call module.
2. **"Couldn't check" is never reported as "fine":** it is asked again or raised, and never read
   as started or reported.
3. **One part, one job:** `deploy.py` is about 235 lines with one public function. `stage.py` lost
   about 35 lines.
4. **Stated contract, checked:** the contract is `stage_contract` (names, may_act_on, stuck_on).
   The conveyor tests run every call through it.
5. **Tests prove behavior:** 78 new tests, run on the stage and on the conveyor.
6. **Nothing dead:** `THE_DEPLOY` was removed, and its pins were rewritten.
7. **Documents match the code:** the `deploy.py` and `calls.py` docstrings say the order and each
   branch. `stage.py`'s docstring and the two pinned tests' docstrings were updated.
8. **Standards checked by a machine:** the words and exception text checks pass.

## Standards followed

- **Code Brain 5 (BLOCK):** no reply text, refusal, token or address reaches a line, reason or
  error. Reasons are fixed constants or the call module's fixed words.
- **Code Brain 4 (BLOCK):** the one `except CouldntCheck` raises again by name, with a comment.
  Nothing is swallowed.
- **Code Brain 3 (BLOCK):** no log line was added.
- **Code Brain 8 (WARN):** errors name types and fixed cases, never an error's text.
- **Roads linting-formatting, ci-gate and testing-strategy:** Ruff, pyright and `make check` were
  run, and behavior tests sit next to the area's rule tests. `make check`'s tests step can't pass
  on this host (concern 2); CI is the gate.
