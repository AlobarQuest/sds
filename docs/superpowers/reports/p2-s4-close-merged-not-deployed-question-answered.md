# Question from W-513: p2-s4-close-merged-not-deployed

Stop point hit: "a file outside the new helper file, `src/sds/instance/web/record_reply.py`, and the two
test directories must change" (and, as a result, existing tests outside the pre-authorized set would fail).

## What I found

The place `record_reply._place` gives is read by Change Manager in a closed form:

- `src/sds/change_manager/reading.py` `PLACE_FORM` lists the place's keys, and `_fields` refuses a place
  whose keys aren't exactly those (`given.keys() != form.keys()` → `NotItsForm`). Its `Place` dataclass
  is built with `Place(**fields)`, so an extra key also has no field to land in.
- The key names have one home in `src/sds/instance/web/wire.py` (`CLOSED`, `MAY_ACCEPT`, ...), imported by
  both `record_reply` and Change Manager's reader. A new key named only in `record_reply.py` would be a
  second home (build quality 1).

Proof: with a throwaway edit adding `"merged_but_not_deployed": False` to `_place` (reverted; the tree is
clean), `uv run pytest -x tests/change_manager` fails at once:
`tests/change_manager/acceptance/test_rule_10.py::test_rule_10_a_signed_in_person_accepts_and_the_record_holds_it_as_theirs`,
with Change Manager logging `taken="couldn't check"` for the `/record` read. So adding the field within my
two source files alone makes every Change Manager read of a work in the flow couldn't check.

## What I need

Permission to also change:

1. `src/sds/instance/web/wire.py`: add `MERGED_BUT_NOT_DEPLOYED: Final = "merged_but_not_deployed"` beside
   `CLOSED`.
2. `src/sds/change_manager/reading.py`: add the key to `PLACE_FORM` and a field to its `Place` dataclass.
3. Existing tests under `tests/change_manager/` that build a place by hand with the exact key set
   (e.g. `AT_THE_GATE` in `tests/change_manager/acceptance/`, the place fixtures in
   `tests/change_manager/test_reading.py` / `test_rule_30.py`), to add the key.

(The page, `src/sds/change_manager/page_text.py`, would not change: showing the field to a person on the page
is out of this handoff's scope unless you say otherwise.)

## A second, smaller choice (choice 4)

The field is a JSON boolean. When the helper's read raises (a person's merge reply, an unreadable one), the
handoff says the reply "follows the existing path for a record SDS can't judge" — that path today sets
`may_accept` false and `refusal` to `CouldntRead`. For the new field itself, I'd give `null` (couldn't
check, never false), so the form in Change Manager is `(bool, NoneType)`. Alternative: keep it strictly
bool and put `CouldntRead` in `refusal` — but `refusal` is already `refusal_to_accept`'s, and a closed work
already has `refusal = "CLOSED"`, so overloading it would hide one of the two facts. **My recommendation:
`null` for couldn't check.** Confirm or choose otherwise.

## Recommendation

Allow items 1-3 and `null` for couldn't check. The helper stays in `src/sds/release/not_deployed.py` as the
handoff suggests; nothing else changes.
