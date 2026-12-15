Outcome: done

# Report: the health and running-commit modules as stations (p2-s4-read-stations)

Worker W-576, branch `hq/p2-s4-read-stations`, base `40dcb32`. `origin/main` hadn't moved when I merged it before the
final push.

## What I built

- **`src/sds/modules/health/station.py`** (new): `HealthStation(actor, outbound, *, timeout)`. The constructor refuses an
  actor that isn't an `Actor` of kind `MODULE` with `ValueError`, and checks the timeout with the guard's `seconds`. Nothing
  comes from settings or the environment. `call(asked)` refuses any call that isn't a `ModuleCall` to `"health"` with
  `ValueError`, in fixed words that don't repeat the ask. It reads host and path with `call.asked()`, whose `ValueError`
  passes through. It then builds a `HealthReader` for that address, reads once, and returns
  `Reply(by=actor, data=reply(host, path, answer))`.
- **`src/sds/modules/running_commit/station.py`** (new): `RunningCommitStation`, the same shape over
  `RunningCommitReader` and the running-commit `call`.
- **`acted_on` and `deleted`**: both are left empty. `reply_problem` requires them to be subsets of the call's
  `may_act_on` and `may_delete`, so an empty tuple always passes, and a read acts on nothing. So the stop point about
  `may_act_on` didn't arise.
- **The same call again**: each station's docstring says a read acts on nothing, so a second call is a fresh read and may
  answer otherwise. The record keeps the first reply it took, and the station holds no memory. No conveyor test or
  `reply_problem` needs the second reply to equal the first: `tests/orchestrator/` wasn't touched, and nothing there
  failed.
- **No shared helper**: each `call` is six lines and each constructor four. Sharing them would need a base class that
  passes in the module name, the reader class, and the two call functions, and that costs more than it saves. I chose
  build quality 3 over 1 here.
- **Docstrings**: `health/reader.py` and `health/__init__.py` no longer say "no station joins it to an instance yet". They
  now name `station.HealthStation` and say the wiring builds it. `running_commit/reader.py` and `running_commit/__init__.py`
  name `station.RunningCommitStation` in the same way. Only docstrings changed in those four files.

## Tests and checks

Tests were committed first (`f63680b`), then the code (`6ea085a`). The tests are under `tests/modules/health/station/` and
`tests/modules/running_commit/station/`, a sub-directory each, because the existing `test_rule_23.py` and `test_rule_25.py`
beside the modules belong to other pieces. Each sub-directory has:

- `conftest.py`: a made-up module actor, an `asking(call)` helper, a call to the module, and the `station` fixture over
  the module tests' fake app and the real outbound guard.
- `test_station.py`:
  - Health: 200, 500, 404, and 302 read back through `read_reply` as passed or failed, and no answer reads back as
    couldn't check.
  - Running commit: a good body reads back as reported with the commit. A body that isn't JSON, holds no commit, or lacks
    the field, and a 503, read back as couldn't check, as does no answer.
  - Both: the reply is by the module's actor, acts on nothing and deletes nothing, and passes `reply_problem`. A second
    call is a fresh read. A call to the other module, a person call, a model call, and four malformed asks are each
    refused with `ValueError`, nothing is sent, and the marker isn't in the error. A non-module actor and a bad timeout
    are refused when the station is built.
  - No reply holds the app's distinctive marker.
- `test_rule_25.py`: the one GET goes to the asked host and path, a host and path other than the fixtures' defaults.
- `test_rule_23.py`: the outbound guard is called with `credential=None` (D-142), and no Authorization header is sent.
  Nothing the app sends (other than a commit) reaches the reply's data or `repr`.

Checks run:

- The station tests failed before the code (`ModuleNotFoundError`), then passed: `tests/modules/health` and
  `tests/modules/running_commit` together gave 467 passed.
- The area, word, exception-text, type, lint, and format checks all passed.
- `code-standards risk`: `normal`, so `vendor-review` wasn't needed.
- `/code-review` (medium): no findings.
- Final `make check`: see "Prove it" below.

## Prove it

Collected tests: **16,700** at `24ecfb2` (16,644 at `40dcb32`; the 56 new tests are the stations').

`make check` locally at `24ecfb2` (the report commit), with
`SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_576`, a database I created with `createdb` and dropped afterwards:
`all checks: failed: tests`. Every other check passed: lint, format, types, recorded failures (0), areas, words, secrets,
secret files, pins, and exception text. All 1,174 failing tests fail on the same error, `fe_sendauth: no password
supplied`. The record's fixtures log in as login roles they create with no password, and this machine's `pg_hba` trusts
only the user `devon` over TCP and asks every other role for scram-sha-256. Earlier workers' reports note the same
limitation. Nothing under `tests/modules/` failed. The failures include
`tests/checks/test_make_check.py::test_the_clean_tree_is_passed`, which runs the whole check and so meets the same database. CI on PR #218 (run 49112434501), on `4bfc46c`, with a server the fixtures can log in to: `make check` gave
`all checks: passed`, with `tests: passed (16700 tests collected, 16700 passed)`. This commit changes only this report.

## Files changed

- New: `src/sds/modules/health/station.py`, `src/sds/modules/running_commit/station.py`, and
  `tests/modules/{health,running_commit}/station/{conftest.py,test_station.py,test_rule_23.py,test_rule_25.py}`.
- Docstrings only: `src/sds/modules/health/{__init__.py,reader.py}` and `src/sds/modules/running_commit/{__init__.py,reader.py}`.

## Self-review

- The station catches nothing. The readers already turn a refused or unanswered GET into couldn't check. Any other
  exception reaches the conveyor, which turns it into `StationRaisedError` (Code Brain 4).
- `call`'s parameter is named `asking`, because the module's `asked` function is imported under that name. It's
  positional-only, as in the `Station` protocol, so the name doesn't matter to a caller. The return type is `Reply`, which
  is narrower than the protocol's `Reply | None`, and the type check passes.
- The station doesn't check that the actor's name matches the module. The wiring names the actor, and the handoff asked
  only for kind `MODULE`.

## Concerns

1. **Import direction.** This is the first import from `sds.modules` into `sds.orchestrator` (`actors`, `calls`).
   `orchestrator` already imports `modules.health.call` and `modules.running_commit.call`, so the two packages now import
   each other. No module imports itself in a loop: `orchestrator.calls`, `actors`, and `stages` import nothing from
   `modules`, and `call.py` doesn't import `station.py`. The handoff places the stations in `modules/`, so I took this as
   intended. If HQ treats a package-level loop as an import cycle, it's a stop point I read as settled.
2. **The modules contract.** `src/sds/modules/__init__.py` has a "Takes in" section that lists the health and
   running-commit reads' inputs (host and path, outbound guard, timeout). It doesn't mention the stations, which take a
   module actor and a call. The file is outside what I own, so I left it. It's incomplete, not wrong (build quality 7).
   The wiring piece, or a follow-up, should add the stations to it.
3. **Standards.** The handoff's Standards section covers everything this change touches. Nothing is logged.

## Rules followed

- **5** (the flow runs one way): doesn't apply. A station replies to one call and moves no work.
- **6** (every stage accounted for): doesn't apply. No stage's record changes.
- **21** (no silent waiting, a retry is safe): the read adds no tries of its own beyond the guard's. A second call is a
  fresh read that acts on nothing, so running it again does no harm, and the record keeps the first reply.
- **25** (a module acts only on what its work names): the GET goes only to the host and path the ask names, with a permit
  for that address alone. A station acts on nothing and deletes nothing. Tested in each `station/test_rule_25.py`.
- **30** (outside input is checked): the ask goes through the module's strict `asked()`. The app's reply is judged by the
  existing `replies` parsers, and the station's reply is written by `call.reply`, which `read_reply` checks strictly.
- **9, 10, 27, 36**: don't apply. These stations read; rollback, acceptance, fingerprints, and holds belong to other parts.
- **11** (the record names who acted): every reply is `by` the module's actor, and the station refuses any actor that
  isn't kind `MODULE`.
- **28** (add-only record): doesn't apply. The station doesn't write to the record.
- **18** (no full hosting credential): the station holds no credential at all.
- **19** (the app can't reach its instance): the instance sends one GET to the app and takes only the reply.
- **23** (secrets never on a command line, in a log, or in the record): every GET goes with `credential=None` (D-142). No
  reply or refusal repeats the app's body or the ask's text. Tested in each `station/test_rule_23.py`.
- **26** (least access): the station holds only an actor, the guard, and a timeout. Each read uses the reader's GET permit
  for one host and path.
- **14** (instances differ only in settings and secrets): every instance has these stations. Nothing is client-specific.
- **15, 33**: don't apply. Nothing about creating or pinning an instance changes, and no dependency was added.
- **35** (the Warden's stop): doesn't apply. The station is called by the conveyor, which the stop governs.

## Build qualities

1. One home for each fact: module names, ask and reply shapes, and permits all come from the existing `call`, `reader`,
   and outbound modules. Nothing is copied.
2. Couldn't check is never fine: a reader's couldn't check reaches the reply as couldn't check, and the tests prove it.
3. One job each: each station is one class, about 35 lines with its docstring. No shared base (see above).
4. Stated contract, checked: the stations implement the `Station` protocol, and the type check and `reply_problem` tests
   check the reply.
5. Tests prove behavior and run: 56 new station tests, all passing.
6. Nothing dead: the readers' stale "no station yet" lines were removed.
7. Documents match the code: the readers' and modules' docstrings name the stations. The gap in the `modules/__init__.py`
   contract is in Concerns 2.
8. Checked by a machine: rule tests 23 and 25 for the stations, in the rule-test naming.

## Standards followed

- **Code Brain 4** (never silently swallow an exception): the station catches nothing. A malformed ask's `ValueError`
  passes through, and the readers' existing handled exceptions each become an answer with a reason.
- **Code Brain 5** (never log or echo secrets or bodies): no credential is held or sent. Refusals use fixed words. The tests
  assert that a distinctive marker from the app's body and from the ask is absent from replies and errors.
- **Code Brain 3** (structured JSON logs): doesn't apply. No log line was added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`**: Ruff lint and format passed. `make check` is the gate.
  Tests were written first, use the real outbound guard over a fake app, and make no network call.
