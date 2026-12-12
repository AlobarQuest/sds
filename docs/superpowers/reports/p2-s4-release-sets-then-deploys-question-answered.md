# Question 2: item 6 fails one more test file outside my folders

Worker W-553, handoff `p2-s4-release-sets-then-deploys`.

I applied item 6 and the marker changes HQ allowed:

- `tests/verify/test_statement.py`: `ON_LIST` and `OFF_LIST` now use underscores in place of hyphens.
- `tests/record/settings/conftest.py`: `WORDS` now uses underscores. `NAME = f"PAGE_SIZE-{WORDS}"`
  also had a hyphen of its own, so I made it `PAGE_SIZE_{WORDS}`. That's the same marker change in
  the setting name it builds. Say if you want it undone.

Three more test files then fail, each for the same reason. A setting name with a hyphen is now
refused by the name rule, before the refusal the test means to reach. No assertion would change in
any of them; only the inputs would.

1. **Outside my folders: `tests/record/settings/test_rule_30.py`**, case
   `"a name on no list"`: `HELD | {"name": f"ANOTHER-{WORDS}"}`. The test means to reach the
   version's "not on what it may touch" refusal. That refusal ends in `can't be read: ValueError`.
   Instead, the name rule's refusal comes first, and the record gives it in its own fixed words. The
   fix: `f"ANOTHER_{WORDS}"`, one line, so the case reaches the refusal it means to test.
2. **Inside `tests/propose/`: `tests/propose/settings/test_rule_30.py`**,
   `test_rule_30_a_name_not_on_what_it_may_touch_as_a_setting_is_refused`. It uses
   `f"ANOTHER-{WORDS}"`, `A_FILE` (`app/{WORDS}.py`), and `A_DATABASE` (`app-{WORDS}`) as setting
   names. My plan:
   - Make the first `ANOTHER_{WORDS}`.
   - Give the conftest's may-touch list a file path and a database whose names are valid variable
     names, such as `Makefile_{WORDS}` and `app_{WORDS}`, so the file-path and database cases still
     reach the may-touch refusal.
   - Also add one test that a name the landlord can't set is refused, with fixed words that repeat
     neither the name nor the value.
3. **Inside `tests/orchestrator/`: `tests/orchestrator/verify/test_rule_23.py`**: its
   `MARK = f"zz-verify-marker-{hex}"` is used to build setting names (`ON_ITEM`, `OFF_ITEM`). The
   fix: make the marker `zz_verify_marker_{hex}`, the same marker change.

May I change line 1's input in `tests/record/settings/test_rule_30.py`? I'll make 2 and 3 as
described unless you say otherwise. Nothing else fails: the propose, verify, record settings, and
orchestrator verify suites are otherwise green. Their only other failures are the host's
`fe_sendauth` role logins.
