Outcome: done

# Report: identity and secrets, first piece

Worker W-364. Branch `hq/p2-s4-identity-and-secrets`, from `origin/main` at `a1b1505`. The pull
request is against `main` and isn't merged.

## What I built

All of the new code is in `src/sds/identity_and_secrets/` and `tests/identity_and_secrets/`. It
uses Python and the standard library only. It reads no network, database, file, or environment.
It imports from `sds.orchestrator.actors`, `sds.instance.setting_names`, and
`sds.members_and_directives.people`, and from nothing else outside the area.

1. **A secret's value** (`values.py`; rule 23; ORC-036).
   - `SecretValue` holds a value. `str`, `repr`, `format` (any spec), f-strings, and a log
     formatter show only `SecretValue(sha256:…)`.
   - Pickling, `copy`, and `deepcopy` raise `TypeError`. `__slots__` leaves `vars()` nothing to
     list.
   - A value isn't equal to a plain string. Two values compare in constant time.
   - The text leaves only through `reveal()`.
   - `Fingerprint` is the full SHA-256 in lowercase hex. `fingerprint_of(text)` is its one home,
     and the machine-caller check uses it too.
   - `scrub(text, held)` replaces each held value in one pass, longest first. Text that holds no
     held value comes back unchanged, and nothing is remembered between calls (the ORCH-040 fix).
2. **Reading from the secret store** (`store.py`; rule 12; ORC-035).
   - `SecretStore` is a vendor-free `Protocol`: the `client` it serves and
     `look_up(name) -> object`.
   - `read(store, client, name)` is the one way in. It refuses a badly shaped name with
     `is_a_name`, reused from `sds.instance.setting_names` rather than copied, and doesn't repeat
     the name.
   - It refuses another client's secret by name with `PermissionError`, before the store is
     asked.
   - It checks the reply (rule 30). A reply that isn't a `StoreAnswer`, that answers for another
     name, or a store that raises, gives couldn't check. None of these is ever reported as not
     there.
   - `StoreAnswer` keeps three cases apart: `THE_VALUE` holds a `SecretValue`, `NOT_THERE` holds
     nothing, and `COULDNT_CHECK` gives a reason. Reading it as true or false raises.
   - The fake store is in `tests/identity_and_secrets/conftest.py`.
3. **Which actor a machine caller is** (`machine_callers.py`; rules 11 and 31; ORC-020, ORC-029,
   ORCH-073).
   - `MachineCredential(fingerprint, actor)` refuses a missing actor, an actor that isn't an
     `Actor`, and any kind outside the allowlist `{INSTANCE, MODULE}`. A person and a model are
     refused.
   - `MachineCallers` refuses anything that isn't a `MachineCredential`, a fingerprint listed
     twice, and more than two credentials for one actor (the old and the new, during a change).
   - `actor_for(presented)` compares the presented credential's fingerprint with every listed
     fingerprint, in full, with `hmac.compare_digest` and no early exit. It gives the one actor
     or raises `NotAMachineCaller`, with the same message for every case. An empty, blank,
     non-text, or unknown credential, and text that isn't valid Unicode, are all refused. No
     default is ever given.
4. **A command line never holds a secret** (`commands.py`; rule 23; ORC-022, ORC-024).
   - `command(arguments, environment)` refuses a `SecretValue` in the arguments. It also
     refuses an argument that holds the text of any value the environment holds.
   - It refuses one string given as the arguments, a non-text argument, an empty command, and a
     badly shaped variable name.
   - `Command.environment()` reveals the values only when it's called. The `Command`'s `repr`
     shows values by fingerprint.

The area's `__init__.py` statement says what this piece takes in and gives out, and nothing else.
I changed no other area's statement.

### Small choices the model leaves open

- **Fingerprint.** The full SHA-256, not version 1's 16-hex prefix plus length. The machine-caller
  check authenticates against it, and version 1 compared full bearer hashes. Version 1's prefix
  matching was for a person typing part of a fingerprint into `/review`, and that belongs with
  Change Manager.
- **A secret's name** has the same form as a setting's name (`is_a_name`): lowercase letters and
  underscores, at most 60 characters. I reused it rather than adding a second pattern.
- **Overlap.** At most two credentials for one actor. There's no time limit in this piece; see
  detail rule 134.
- **A store that raises** gives couldn't check, naming only the exception's type, because an
  adapter's message can hold a value.
- **The scrub mark** is `[scrubbed]`.
- **Variable names** allow lowercase, so `https_proxy` passes.
- **What `actor_for` takes.** It takes the presented credential as plain text, as it comes
  in a request. A credential already wrapped in `SecretValue` is refused, which fails closed; a
  later caller needs to pass the text.

## What I moved from version 1 (orchestrator `6d63d245`)

- **ORC-036, `src/rotation_worker/values.py`.** I moved the `Value` class (as `SecretValue`):
  `__slots__`, `reveal`, the constant-time `same_as`/`__eq__`, the fingerprint `repr`, and the
  refused serialization (`__reduce__` became `__reduce_ex__`, which also refuses `copy`). I also
  moved the refusal of empty or padded text, and `scrub`.
  - Changed: `scrub` takes the held values and keeps no process-wide `_TOUCHED` set, and it
    replaces in one pass. These ended ORCH-040.
  - Changed: the fingerprint is the full hash. `Fingerprint.matches` (prefix matching) wasn't
    moved.
  - Added: `__format__`.
- **ORC-035, `src/rotation_worker/secret_store.py`.** I moved the idea of a vendor-free store
  contract, reduced to the read. `create`, `write`, `delete`, `find`, and `revised` are left for
  rotation (question 7). `read_key` and `read_as` (the App key class) are left for the GitHub
  piece. `StoreError` became the couldn't-check answer, because raising let a caller treat a
  failure as it liked. `BwsStore` and `KeychainStore` weren't moved: the first waits on the
  adapter, and the second goes, with the Mac it served.
- **ORC-029 and ORC-020, `src/orchestrator/identity/auth.py`.** I moved the constant-time hash
  compare, the one refusal message that discloses nothing, the refusal of a person's identity on
  a machine credential, the rule that one fingerprint names one actor, and the overlap of an old
  and a new hash. Version 1's `previous` with `until`, `MAX_PREVIOUS_OVERLAP`, the registry, and
  `authenticate_human` weren't moved.
- **ORC-022 and ORC-024.** These are shell scripts. I didn't move their code. Their rule, a token
  in the environment and never in an argument, is `command()`.

## Tests and checks run

| What | Result |
|---|---|
| `make check`, local, at `3a830be` (the report commit; its code is the same as `0fb3d77`) | `all checks: passed`: lint, format, types, tests (1658 collected), areas, and words |
| Two earlier local runs: one started at `a1b1505` while I wrote the new files, and one at `0fb3d77` while I wrote this report | both failed at `tests/checks/test_make_check.py:374`, because I changed the tree while the check ran (see concern 5). The first also failed `words` on a listed word in a docstring, which I reworded. A run at `adf6e64`, with nothing edited during it, passed |
| CI, [PR 8](https://github.com/AlobarQuest/sds/pull/8), run 46548491849, at `3a830be` | success: `tests: passed (1658 tests collected …)`, `words: passed (121 files)`, `all checks: passed` |
| Collected tests | before: 1536 (main's CI run 46543566310 at `a1b1505`); after: 1658 (122 new, all in `tests/identity_and_secrets/`) |
| `ruff check`, `ruff format --check`, `pyright` | clean, with no suppression comments added |
| Rule tests written before the code | ran and failed with `ModuleNotFoundError`, then passed once the code was in |

### Five mutations

Each was applied to a copy of `HEAD` in `/tmp`, not to the worktree, and each made tests fail.
With every mutation reverted, all 122 tests pass.

| # | Mutation | Tests failing |
|---|---|---|
| 1 | `repr` shows the value (`SecretValue({self._text})`) | 4, including `test_rule_23_a_held_value_never_shows_as_text`, `…_in_a_formatted_log_line`, `…_a_store_answer_shows_no_value` |
| 2 | Scrub changes text with no held value (redacts "empty", as version 1 did) | 2: `test_scrub_leaves_text_with_no_held_value_unchanged`, `test_scrub_forgets_values_from_earlier_calls_and_from_making_them` |
| 3 | A credential that names no actor becomes a module | 3: `test_rule_11_a_credential_that_names_no_actor_is_refused[None, "instance-a", ""]` |
| 4 | The store answers "not there" when its reply wasn't an answer | 4: `test_a_reply_that_isnt_an_answer_couldnt_check_and_is_never_not_there[…]` |
| 5 | Another client's secret is read (the client compare is removed) | 2: `test_rule_25_another_clients_secret_asks_the_store_nothing`, `test_another_clients_secret_is_refused_by_name` |

## Reviews

- **`code-standards risk`.** The verdict is `high-risk`, because the secrets rule matches every
  file. That required both reviews.
- **`/code-review` (high).** It made seven findings, and I fixed six:
  - A store that raised escaped `read`; it now gives couldn't check.
  - A surrogate in a presented credential raised `UnicodeEncodeError` and repeated part of the
    credential.
  - One string as the arguments was split into characters.
  - Scrub could match inside its own mark.
  - `StoreAnswer` didn't type-check `name` and `reason`.
  - Lowercase variable names were refused.

  The seventh finding is that an adapter's free-text reason could hold a value. I kept it as a
  concern for the adapter's piece; the `Protocol` docstring now states the duty.
- **`vendor-review`.** Claude and Codex ran, and both seats completed. agy: off by configuration.
  The review was for commit `02a9bd8`, output directory `/tmp/vendor-review-3hbelxir`. It kept
  three findings, and none was dropped.
  - **High, from Codex, reproduced.** `StoreAnswer("…", Read.NOT_THERE, value="plaintext")` was
    accepted, so a raw text value could ride on a non-value answer and show in its `repr`. Fixed:
    `THE_VALUE` needs a `SecretValue`, and the other two answers need `None`. The fix has a
    regression test.
  - **Low, from Claude, reproduced.** `SecretValue.__eq__` raised on a surrogate. Fixed: equality
    and the fingerprint share one encoding helper.
  - **Low, from Claude, cited.** An unsalted SHA-256 lets a short, client-chosen value be guessed
    from its fingerprint. I didn't change it; see the concerns.

  Both reproduction tests (`/tmp/vendor-review-3hbelxir/repro/test_repro.py`) failed before the
  fix and pass after it, at `0fb3d77`. The two fixes in `0fb3d77` came after both reviews and
  weren't reviewed again; their tests and the mutations cover them.
- **Blast radius** (from `blast-radius.md`): every changed file is new, and only this area's
  tests import them. Nothing else in the repository calls this code yet.

## Files changed

- `src/sds/identity_and_secrets/__init__.py` (statement)
- `src/sds/identity_and_secrets/values.py`, `store.py`, `machine_callers.py`, `commands.py`
- `tests/identity_and_secrets/conftest.py` (fake store and made-up values)
- `tests/identity_and_secrets/test_rule_11.py`, `test_rule_23.py`, `test_rule_25.py`,
  `test_rule_31.py`
- `tests/identity_and_secrets/test_values.py`, `test_store.py`, `test_machine_callers.py`,
  `test_commands.py`
- This report

I touched nothing that other workers own, and nothing in the `Makefile`, `src/sds/orchestrator/`,
or `PROJECT.md`. I added no dependency.

## Self-review

- Each part has one job and fits on a screen. The longest file is `store.py`, at about 90 lines.
- Every test value is an obvious placeholder (`made-up-value-for-tests-1`), nowhere near a BWS
  token's shape.
- A refusal never repeats a secret's value. A test checks this for the value constructor, a badly
  shaped name, an argument that holds a value, an unknown credential, a raising store, and a
  surrogate credential.
- The rule tests can't pass by accident. Each rule test was in place and failing before its code,
  and mutations 1, 3, and 5 break rule tests.
- `SecretValue` can still be read through `object.__getattribute__(value, "_text")`. Python can't
  stop that. The type's aim is that no value shows by accident.

## Concerns

1. **Unsalted fingerprint.** `fingerprint_of` is a plain SHA-256, as version 1's was. For a value
   SDS generates with high entropy, that's sound. For a short value a client chose, a fingerprint
   in the record can be guessed offline. A keyed fingerprint (HMAC with an instance key) would end
   it, but that key is a secret and possibly a setting, which this piece can't hold. I recommend
   that the record's piece decide it before a client's own value is fingerprinted into the
   record.
2. **An adapter's reason.** `read` can't check that an adapter's couldn't-check reason holds no
   value. The `Protocol` states the duty. The Bitwarden adapter's tests need to hold it, for
   example by building reasons only from fixed text, as `read` does.
3. **Code Brain 4 and logging.** `read` catches `Exception` from `look_up` and turns it into
   couldn't check. The catch has an inline justification, but it doesn't log, because the handoff
   says to add no logging. The exception's type is in the answer, so the failure isn't silent;
   the traceback is lost. When the area gains logging, the catch can log the type, not the
   message.
4. **The secret's name form.** Reusing `is_a_name` ties a secret's name to a setting's form. If a
   secret's name ever needs a different form, it needs its own home in this area.
5. **Editing during `make check` fails it.** `test_make_check.py`'s archive test compares the
   tree before and after, so a file written while the check runs fails the run. It cost two local
   runs here. The repository's `CLAUDE.md` is another worker's to change, so I raise it for HQ.
6. **No standard was missing.** The task touched no concern that the Standards section doesn't
   cover.

## Version 1 findings

- **X-017** (lane identity and secrets in seven places): **not ruled out by this piece.** This
  piece gives one home for a secret's value, the read contract, and the machine-caller list's
  shape. The seven places become one only when the secret inventory (ORC-021, ORC-023) and the
  adapter exist, and both wait on the "Not settled" security standards.
- **ORCH-073** (an M2M credential with no role authenticates as WORKER): **ruled out here.** A
  `MachineCredential` with no actor, or with a person's or a model's kind, is refused when it's
  built. The list refuses anything else, and `actor_for` gives no default. `test_rule_11_*` and
  `test_rule_31_*`, plus mutation 3, hold this. Refusing to start with a bad list belongs to the
  instance's start (rule 20), once the list is a setting or a secret.
- **ORCH-040** (scrub redacts "empty"): **ruled out here.** Scrub replaces only the values it's
  given and remembers nothing. `test_scrub_leaves_text_with_no_held_value_unchanged` and
  `test_scrub_forgets_values_from_earlier_calls_and_from_making_them`, plus mutation 2, hold this.
- **INV-012** (one broker token reaches what per-lane identity kept apart): **not ruled out by
  this piece.** The store contract serves one client and refuses another client's secret, which
  is the client-level half. Which secrets each part of an instance may read is rule 26 and the
  secret inventory's, and the broker's own reach is the adapter's and the instance's. Both wait
  on the security standards.

## Version 1 detail rules

- **122** (rotation execution: held values, executor steps, Actions secrets, `postgres-role`, ping
  checks): **split.** The held-value part is kept here as a stated contract with tests
  (`SecretValue`, `scrub`, `test_rule_23_*`). The rest belongs to rotation, which waits on
  question 7, and to the GitHub and landlord pieces.
- **134** (self-issued bearers overlap with a previous hash until the old one is removed; a seven-day
  backstop; an eight-day start cap; the setting is generated; no restart while a launched run is
  live): **split.**
  - The overlap is kept here as a stated contract with tests: two credentials may name one actor,
    and one credential never names two.
  - The backstop and the start cap are durations, and so settings. They belong to rotation
    (question 7) and to the instance's settings. Declaring them here would need a setting, which
    is a stop point.
  - "Generated, never hand-edited" belongs to rotation and to the instance's one repeatable
    process (rule 15).
  - "No restart while a launched run is live" belongs to the orchestrator and the instance.

## Rules followed

- **Rule 1.** This piece makes no change to a member. It doesn't apply.
- **Rule 2.** This piece doesn't act. It doesn't apply.
- **Rule 5.** No flow is involved. It doesn't apply.
- **Rule 6.** No stage runs. It doesn't apply.
- **Rule 7.** No approval or directive is set. It doesn't apply.
- **Rule 8.** No house rule is involved. It doesn't apply.
- **Rule 11.** A machine caller is named as exactly one actor, an instance or a module, or is
  refused. Held by `test_rule_11.py`. Left for later areas: the record's entry naming that actor
  (the record), and a person's identity (Change Manager).
- **Rule 12.** A store serves one client, and `read` refuses another client's secret before the
  store is asked. These are ordinary tests in `test_store.py`. The handoff leaves rule 12's tests
  to plan step 6, and rotating one client's secrets alone waits on rotation.
- **Rule 21.** Every part here is pure and can run again without harm. The time limits belong to
  the orchestrator.
- **Rule 23.**
  - Held here, by `test_rule_23.py`: a held value never shows in `str`, `repr`, `format`, a
    formatted log line, a refusal message, a store answer, or a `Command`; it's never pickled or
    copied; and it's refused in a command's arguments but passes in the environment.
  - Left for the record (ORC-037 and ORC-200): "never in the record", the screen of what's
    written. That test waits for the record's write path and the copied scanner's token shapes.
  - Left for the adapter: a vendor's reply reaching a log. That test waits on the adapter.
- **Rule 24.** Exposure and rotation are left out. Its test is in plan step 6.
- **Rule 25.**
  - Held here, by `test_rule_25.py`: a read asks the store for the one name it names, an answer
    for another name is never used, and a wrong-shaped name or another client's secret asks the
    store nothing.
  - "A step that deletes says what it will delete" belongs to rotation, since this piece doesn't
    delete.
- **Rule 28.** Nothing writes to the record. It doesn't apply.
- **Rule 30.** `read` checks the store's reply (its type, its name, and its shape through
  `StoreAnswer`) before it's used. `actor_for` checks the presented credential.
- **Rule 31.**
  - Held here, by `test_rule_31.py`: a machine caller is only an instance or a module, and every
    other kind is refused.
  - Left for the record and Change Manager: the approval's entry and a person's proven identity.
- **Rule 35.** No acting here. It doesn't apply.
- **Build qualities.**
  1. One fingerprint function, and one name form, reused.
  2. A read has three answers, and couldn't check is never not there.
  3. There are four small files, and each does one job.
  4. `read` is the stated contract, and it checks the store.
  5. 122 tests run.
  6. Nothing dead.
  7. The statement says only what's built.
  8. `make check` runs ruff, pyright, the tests, areas, and words.
- **Rule tests not written** (the list of recorded failures, D-92 answer A, isn't there yet): rule
  23 "never in the record", and rule 11 "the record names who acted" for a machine caller. Both
  need the record's write path.

## Standards followed

- **Code Brain 4.** `read`'s one catch has an inline justification and turns into the
  couldn't-check answer, naming the exception's type. It doesn't log, per the handoff (concern 3).
  There's no `except …: pass`.
- **Code Brain 5.** Nothing logs. No refusal message, answer, or `repr` holds a value, and the
  tests check this.
- **Code Brain 3.** No logging was added.
- **Code Brain 6.** There's no `print()`.
- **Code Brain 68.** Each predicate asks one question, and each refuses the unmatched case
  explicitly.
- **Infra Brain 591, 592, and 593.** No BWS token is anywhere. Test values are made-up text,
  nowhere near the token shape. The session-end scanner runs at the end.
- **Infra Brain 1032.** It doesn't apply: rotation is left out, and nothing was exposed.
- **Security standards** (`build-agent-secrets.md`, principles). No value is printed, logged,
  committed, or put on a command line. `command()` enforces the last, and the vendor's UUID is
  the adapter's, which is left out.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`.** Ruff and pyright are clean.
  There are no suppression comments. `make check` and CI are the gate. Tests prove behavior, and
  mutations show they fail when the behavior breaks.
- **Infra Brain 212.** It doesn't apply: nothing has a domain.
