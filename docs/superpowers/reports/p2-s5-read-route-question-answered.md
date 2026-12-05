# Question: p2-s5-read-route (W-445)

## The stop point

The read route can't call `read_the_record` with the record the factory gives it unless
`application.py` changes. The handoff names that as a stop point ("nor `application.py` unless the
factory's inputs must change (then stop and ask)").

- `read_the_record(record: WorkList, members)` needs `works()` (`src/sds/record/work_list.py`).
- `client_paths(..., record: Record, ...)` and `web_application(..., record: Record, ...)` both take
  `sds.orchestrator.record.Record`, which has `entries` and `add` and no `works`.
- Pyright (basic, run by `make check`) refuses the call. I checked this with a scratch change and
  then reverted it:
  `Argument of type "Record" cannot be assigned to parameter "record" of type "WorkList" ...
  "works" is not present (reportArgumentType)`.

`PostgresRecord` has `works()`, so the production record already fits. Only the type differs.

## Options

1. **Narrow the type (recommended).** In `client_paths.py`, add one protocol,
   `class ReadsAndAdds(Record, WorkList, Protocol)`, and take `record: ReadsAndAdds`. In
   `application.py`, change only the `record` annotation to `ReadsAndAdds`, plus its import and the
   docstring's word for the record ("the record the paths read and add to" already says this). The
   factory's names, order, and arity don't change. I ran this as a scratch change: pyright gives
   0 errors over the whole tree, and no test file needs to change. `tests/instance/web/conftest.py`'s
   default `InMemoryRecord` has no `works()`, but no test reaches the read route with it, and the
   inputs travel through an untyped dict, so pyright doesn't flag it.
   Files touched outside the handoff's list: `src/sds/instance/web/application.py` (two lines).
2. **Narrow when the route runs.** Keep `record: Record` everywhere. In the read route, check for
   `works()` with a runtime-checkable protocol in `client_paths.py` and answer 503 when it's
   missing. This touches no other file, but the factory then accepts a record that can't serve one of
   its routes, and nothing checks that contract until a call arrives (build quality 4). I don't
   recommend it.

## Checked, not stop points

- `checks/area_check.py` sets no import limits between areas, so the instance can import
  `sds.record.read_the_record`, `sds.record.rows`, and `sds.record.work_list`.
- The path I plan to use is `GET /record`. "record" isn't on the refused word list.

## What I need

Choose option 1 or 2. If you choose 1, confirm that the two-line change to `application.py` is
allowed.

## HQ's answer

Option 1: add `ReadsAndAdds(Record, WorkList, Protocol)` in `client_paths.py`, and in
`application.py` change only the `record` parameter's annotation, its import, and the docstring's
word for the record if needed. The read route's tests must use a record that really has `works()`.

## Correction after the answer

The question said `PostgresRecord` has `works()`. It doesn't: `works()` is on `PostgresWorkList`,
which only reads. No class in `src/` meets `ReadsAndAdds` yet. The tests use a fixture record,
`ReadsAndAddsOnPostgres` in `tests/instance/web/client_paths/conftest.py`, that is a
`PostgresRecord` and lists works through a `PostgresWorkList` on the same engine. The wiring piece
needs to build such a record. The report lists this under concerns.
