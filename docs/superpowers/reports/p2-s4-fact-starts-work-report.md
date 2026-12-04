Outcome: done

# Report: a fact with a declared kind starts work (D-118 and D-120, piece 2a)

Worker W-423. Branch `hq/p2-s4-fact-starts-work`, PR #62 (https://github.com/AlobarQuest/sds/pull/62),
not merged. Head `d421814`. `origin/main` was still `374963b` when I merged it before the final push, so
the merge added nothing.

## What I built

- **A kind of fact** (`src/sds/intake/kinds_of_fact.py`, new). `KindOfFact(name, values, rule)`: a name,
  the names of its values (each once), and a rule from those values to a `KindOfChange` or None. Code
  declares kinds in a `Declared` list, as it does `KindOfChange`.
  - **Why this name:** it says what the thing is in the model's words ("a reported fact starts work only
    when its kind … names a kind of change"), and it pairs with `KindOfChange`.
  - `kind_of_change(kind, values, changes)` gives the rule's three outcomes. A declared kind of change
    comes back as the declared one. None comes back as None. Can't tell raises `CantTellError`: the rule
    raised, returned a `KindOfChange` that `changes` doesn't declare, or returned anything else (a name,
    `False`, `0`). Its message names a type at most, never a value or what the rule returned.
  - The rule reads the values through a read-only mapping, so it can't change them.
  - No real kind is declared in `src/`.
- **`Reported` gains `kind` and `values`** (`src/sds/record/member_entries.py`). `kind: str | None = None`;
  `values: tuple[tuple[str, str], ...] = ()`, held sorted by name, so the same fact sent again, values in
  any order, is the same entry.
  - With no kind, a fact holds no values and any actor may report it, as before.
  - With a kind, `__post_init__` refuses any actor but a module (rule 22). It also refuses a value that
    isn't a pair of non-blank texts, and a value name given twice.
  - The docstring says this.
- **The stored body** (`src/sds/record/bodies.py`, `src/sds/record/fields.py`).
  - A fact with no kind stores `{"happened": ...}`, today's body byte for byte.
  - A fact with a kind stores `{"happened", "kind", "values"}`.
  - Reading needs `Fields.has(name)`, under HQ's scope amendment (see Departures). A body with `kind` but
    no `values`, or the reverse, is refused as a missing field. So is `"kind": null`.
- **`Happened`**, the work's first entry (`src/sds/orchestrator/entries.py`). At Intake, round 1, by a
  module only. It names `client`, `member`, `fact` (the fact's own name), and `kind` (the kind of change's
  name). Its name is its work's, as `Requested`'s is. It holds no values: they stay in the `Reported`.
  - **Why this name:** the model names the two doors "someone asked" and "something happened". `Requested`
    is the first door's first entry, so `Happened` is the second's.
  - The record keeps and reads it: `KINDS` in `bodies.py`, and a sample in `every_kind`.
- **The work's name** (`src/sds/intake/something_happened.py`). `facts_work(member, fact)` gives
  `FACTS_WORK + json.dumps([client, member, fact])`, with `FACTS_WORK = "reported fact: "` declared once.
  JSON keeps two different facts from ever having the same name, even when a name holds `, `. A test
  proves it.
  - `add_a_request` refuses a request whose name starts with the prefix, as `Refusal.A_FACTS_NAME`. It
    checks this after the request's fields and before the members are read or anything is stored.
- **The door** (`something_happened`, signature `(record, works, members, facts, changes, reported)`).
  The checks run in this order, each named:
  1. The fact is whole. That now includes the kind (None or text) and the values (a tuple of pairs, and
     none without a kind).
  2. With a kind:
     - a reporter that isn't a module is refused (`NOT_BY_A_MODULE`);
     - lists that aren't `Declared` give couldn't check;
     - an undeclared kind is refused (`NOT_A_KIND`);
     - value names that aren't exactly the kind's (missing, more, or twice) are refused (`NOT_ITS_VALUES`);
     - each value is held to `KEY_TEXT_BYTES`, must be non-blank text (`NOT_WHOLE`), and is checked with
       `a_character_it_cant_keep`.
  3. The `Reported` is built and screened with `refusal_of`, which covers a secret's shape in a value.
  4. The work's built name is capped at `KEY_TEXT_BYTES`.
  5. The members are checked.
  6. The rule runs, before anything is stored. Can't tell gives couldn't check, naming the error's type,
     and stores nothing. None stores the fact and gives `STORED`. A kind of change builds the `Happened`
     and screens it, stores the `Reported` (a repeat adds nothing), then finds or starts the work.
  - **Finding or starting:** no entry under the name adds the first entry. The same first entry there
    adds nothing. Any other entry is `ANOTHER_WORK`. The docstring says the read and the add are two
    acts.
  - When the fact is stored and its work isn't, the answer's reason starts "the fact is stored, and its
    work isn't started:".
- **The answers** (`src/sds/intake/answers.py`). This is the least the handoff needs:
  - one optional field, `IntakeAnswer.work`, which only stored may name, as non-blank text;
  - `started(work)`;
  - four refusals: `NOT_A_KIND`, `NOT_ITS_VALUES`, `NOT_BY_A_MODULE`, and `A_FACTS_NAME`.
  - A stored answer with no work stays `== STORED`, so today's facts answer as before.
- **The contract** (`src/sds/intake/conformance.py`). `check_something_happened(door, record, works, client)`
  gives the door kinds of its own, made up for the check (`made-up fact`, `made-up change`). It gains six
  points:
  - a fact of a kind starts one work, named, even when sent twice;
  - none starts no work;
  - can't tell stores nothing and repeats nothing;
  - a retry starts the work a failed add left;
  - a kind by a model, a person at the client, the Warden, or an instance is refused;
  - an undeclared kind or wrong values are refused.
  - Its `_is` now also checks the answer's work.
- **The area's statement** (`src/sds/intake/__init__.py`) and `Reported`'s docstring say all this.

## Choices the model leaves open

- **The prefix** is `reported fact: `, in the model's own words.
- **Can't tell is couldn't check**, with the reason "its kind of fact's rule can't tell: …".
- **A request may take any name without the prefix,** including a fact's work name without its prefix.
  A test proves such requests don't stop the fact's work.
- **`NOT_BY_A_MODULE` is checked before the kind is looked up,** so a model's fact is refused for its
  reporter whatever kind it names.
- **The answer names the work by its full name.** That includes the fact's own name and the member's,
  which the door's answers didn't repeat before. The handoff asks that the answer name the work, and it
  holds no value.

## Departures

- **HQ's scope amendment (2026-12-04, about 13:55 UTC):** `src/sds/record/fields.py` gains
  `Fields.has(name) -> bool`, with its test in `tests/record/test_fields.py`. Nothing else in that file
  changed.
  - It differs from how `374963b` handled `Proposed.kind`, which is always present in the stored content,
    as `null` when there's none.
  - The reason is rule 29: a `Reported` row stored in today's shape, `{"happened": ...}`, must stay
    readable. Four record tests insert or assert that shape, and they're unchanged.
  - `Proposed` had no stored rows in an older shape to keep, and its kind is part of the fingerprinted
    content, so it's always written.
- **`src/sds/intake/keeping.py`** gains `WORK_KEYS` and `MEMBER_KEYS`, the two tables' key columns.
  `add_a_request.py` now reads `WORK_KEYS` in place of its own `KEY_COLUMNS`. The door needs the work
  table's key columns too, and importing them from `add_a_request` would make a cycle. So the one copy
  moved to `keeping.py`, which the handoff allows for a shared check. `decide/add_an_answer.py` and
  `orchestrator/cancel_my_work.py` still hold their own copies; they're outside my files, so I left them.
- **Rule 11's count:** `tests/orchestrator/test_rule_11.py`, `test_rule_11_every_kind_of_entry_says_which_actors_it_accepts`,
  goes from 12 to 13. No other `test_rule_11.py` holds a count.

## Tests and checks

- **Collected tests:** 5,159 before (at `374963b`), 5,270 after.
- **`make check`, locally** on head `d421814`, with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_423`:
  `all checks: passed`. Lint, format, types, tests (5,270 passed), recorded failures (0), areas, words,
  secrets, and secret files all passed.
- **CI** on `d421814`: `make check` passed in 6 min 24 s, and the job's log ends `all checks: passed`
  with 5,270 collected. The tests check took about 5 min 38 s, from the types line at 14:05:42 to the
  tests line at 14:11:20 UTC.
- **`code-standards risk`:** `normal`, so no vendor review.
- **`/code-review`** (medium) gave three findings:
  1. A fact can be stored while its work isn't. That's the handoff's order, so a retry starts the work.
     I made the answer say so ("the fact is stored, and its work isn't started: …") and tested it for a
     failed add and for `ANOTHER_WORK`.
  2. A concurrent identical add would read as `ANOTHER_WORK`. I didn't change it: the record treats an
     identical entry as a repeat, not a `ConflictError`, and the handoff asks for the two acts to be
     stated in the docstring, which they are.
  3. Propose stalls on a `Happened` work. That's out of scope: 2b handles it, and
     `OtherWorkNotSettledError` stays.
- **What the tests prove,** by the handoff's list:
  - **Starts one work:** `test_something_happened.py`, on memory and on PostgreSQL. The first entry
    names the client, member, fact, and kind, and is by the reporter (`test_rule_11.py`).
  - **None:** stored, with no work (`test_something_happened.py`).
  - **Can't tell:** the rule raises, returns an undeclared kind, a kind's name, `False`, or `""`. Each
    gives couldn't check, stores nothing in either record, and repeats nothing (`test_rule_30.py`,
    `test_kinds_of_fact.py`, `test_rule_21.py`).
  - **Retry:** three sends give one entry and one work, on both records. After the work moved on, a
    retry still finds it. After one failed add, the answer is couldn't check, and a retry gives exactly
    one work. Another entry first is `ANOTHER_WORK` (`test_rule_21.py`).
  - **Refused by name, storing nothing, repeating no value** (`test_rule_30.py`, `test_rule_23.py`):
    - an undeclared kind;
    - a value missing, a value more, a value twice, or a value under another name;
    - a blank value, a value that isn't text, or a value over the cap;
    - a NUL or half a pair in a value;
    - values that aren't pairs, or are in a list;
    - a kind that isn't text or is blank, or values with no kind;
    - each secret sample in a value.
  - **Actors** (`test_rule_22.py`): a fact with a kind by any non-module actor is refused at the door and
    by `Reported` itself, and by a module it's kept. Today's facts keep every actor
    (`test_rule_11.py`, unchanged).
  - **The name, both ways:** a request with the prefix, or a fact's full work name, is refused and stores
    nothing. Requests stored first under names close to the work's don't stop it. No two facts share a
    name (`test_something_happened.py`).
  - **The cap:** a built name over 512 bytes, with each part under its own cap, refuses before
    anything is stored.
  - **The record:**
    - round-trips a `Reported` with a kind (the samples run through every record test, rule 29's
      included) and the `Happened` sample;
    - refuses five malformed kinded bodies;
    - holds values in their names' order;
    - `Happened`'s own refusals are tested (`tests/orchestrator/happened/`).
  - **Today's behavior:** every earlier test passes. Intake's tests changed only in how they call the
    door, through `tests/intake/conftest.py::happened`, never in what they assert.

## Files changed

`src/sds/intake/{__init__,add_a_request,answers,conformance,keeping,kinds_of_fact (new),something_happened}.py`,
`src/sds/orchestrator/entries.py`, `src/sds/record/{bodies,fields,member_entries,samples}.py`;
`tests/intake/{conftest,test_conformance,test_kinds_of_fact (new),test_rule_11,test_rule_21 (new),test_rule_22 (new),test_rule_23,test_rule_28,test_rule_30,test_something_happened}.py`,
`tests/orchestrator/happened/{conftest,test_happened,test_rule_11}.py` (new), `tests/orchestrator/test_rule_11.py`,
`tests/record/{test_fields (new),test_member_entries}.py`. Plus this report.

## Self-review

- **No import cycle:**
  - `kinds_of_fact` imports only `members_and_directives`;
  - `add_a_request` imports `something_happened`, which doesn't import it back;
  - `record` imports nothing from `intake`, so `Reported` checks its own actor rule.
- **No migration:** both tables keep bodies as JSON, and no column or constraint lists entry kinds.
- **No answer or error message repeats a value, an undeclared kind's name, or what a rule returned:**
  - `Declared.named`'s message, which repeats the name, is never passed on;
  - value names are named in a refusal only after they're found to be the declared ones.
- **`Reported` sorts its values** in `__post_init__` (`object.__setattr__` on a frozen class), so a
  stored body's order is fixed whatever order arrives.
- **Rule tests:** written for rules 11, 21, 22, 23, and 30 in the new structure. None is recorded as
  failing.

## Concerns

- **`request_conformance.py`** (the "add a request" path's contract check) isn't among my files, so it
  has no point for the reserved prefix. The refusal is tested only in `tests/intake/`.
- **The made-up kinds in `src/`:** `sds.intake.conformance` declares `made-up fact` and `made-up change`
  because a contract check needs kinds to give the door. They're named as made up, and nothing else
  in `src/` uses them.
- **A refusal after the fact is stored:** `ANOTHER_WORK` or a failed read of the work's record leaves the
  fact stored with no work. That follows the handoff's order, and the answer says so. A name with the
  prefix can only be held by something other than this door: a row inserted past the path, or a request
  stored before this release.
- **The stage line:** a work started by a `Happened` stalls at Propose (`OtherWorkNotSettledError`) until
  2b. Intake's stage line for this door is still unwritten (queued, as the handoff says).
- **Key columns elsewhere:** `decide/add_an_answer.py` and `orchestrator/cancel_my_work.py` keep their
  own `KEY_COLUMNS` copies of the work table's key (build quality 1). They're outside my files.
- **The test database:** I left `sds_test_hq_w_423` in place, as earlier workers did with theirs.

## Rules followed

- **3** (an instance never changes its own code): not affected. This is a change to SDS, which reaches
  an instance as a release.
- **4** (one front door): work a fact starts enters at Intake, through the "something happened" door, and
  its first entry is at Intake, round 1.
- **5** (the flow runs one way): no flow change. The first entry is at Intake.
- **6** (every stage is accounted for): no stage is skipped or added. Intake's stage line is left out by
  name (queued).
- **11** (the record names who acted): `Happened` is by the module that reported the fact, the same actor
  as its `Reported`, and only a module may write one. Tested in `tests/intake/test_rule_11.py` and
  `tests/orchestrator/happened/test_rule_11.py`. The entry-kind count rises to 13.
- **13** (a model never holds a secret): not affected. No model is called, and no credential is handled.
- **17** (a release goes to ProtoClient's instance first): not affected; no release is made here.
- **21** (work never waits silently; a retry is always safe):
  - a fact sent again adds nothing and finds its one work;
  - a fact stored whose work's add failed starts the work when sent again;
  - can't tell stores nothing, so a retry runs it all again.
  - Tested in `tests/intake/test_rule_21.py` and the conformance check.
- **22** (nothing a model returns decides): only a module reports a fact with a kind, checked at the door
  and in `Reported`. The kind of change comes from code's declared rule, never from a model. Tested in
  `tests/intake/test_rule_22.py`.
- **23** (a secret never appears in the record or a log): a secret's shape in a value is refused by the
  record's own screen, before anything is stored, and the answer never repeats it. Tested in
  `tests/intake/test_rule_23.py`. Can't tell names an error's type only.
- **24** (an exposed secret is dealt with at once): its handling is left out by name in the handoff. The
  door refuses a secret's shape, as before.
- **25** (a module acts only on what its piece of work names): the door adds only the fact's own entry
  and its own work's first entry, and deletes nothing.
- **28** (SDS only ever adds to the record): the door only adds. A different first entry under the name
  is refused, never replaced. The existing rule 28 tests pass.
- **29** (a release never loses an instance's record): a `Reported` stored in today's shape reads
  unchanged, under HQ's amendment. No migration. Rule 29's copy tests run with the new samples.
- **30** (everything from outside is checked before it's used): the kind, its values, and the reporter
  are checked at the door, and the rule's result is checked before anything is stored. Tested in
  `tests/intake/test_rule_30.py`.
- **35** (the Warden's stop outranks everything): not affected; the conveyor isn't touched.

## Standards followed

- **Code Brain 4 (BLOCK, never silently swallow an exception):** every `except` in the new code gives a
  named refusal or couldn't check, or re-raises as `CantTellError`. Each carries an inline "Not
  swallowed" reason, as the door's existing comments do. Nothing is logged, so there's no log line to add.
- **Code Brain 5 (BLOCK, never log secrets or full bodies):** no logging is added, and no answer repeats a
  fact's values, what happened, or a rule's error text. Tests check this for secret samples and for
  value text.
- **Code Brain 3 and 7 (structured logs; log exceptions with context):** not applicable. This piece adds
  no logging.
- **Roads `input-validation` and `idempotency`:** unpaved; rules 30 and 21 are followed in their place.
- **`linting-formatting`, `ci-gate`, `testing-strategy`** (`~/Developer/code-standards/STANDARDS.md`):
  - Ruff lint and format and Pyright pass in `make check`, locally and in CI;
  - no suppression comments are added;
  - tests prove behavior on memory and on PostgreSQL, and none are skipped or recorded as failing.
