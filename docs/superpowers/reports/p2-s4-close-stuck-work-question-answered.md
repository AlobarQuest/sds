# Question: p2-s4-close-stuck-work

Worker W-479, on branch `hq/p2-s4-close-stuck-work`, commit `2c90b82` (pushed; no PR opened yet).

## Where the work stands

The change is built and green. `refusal_to_close` answers None for a place with `stuck` set, after the
closed, cancelled, stopped, and finished refusals. The tests were written first and seen to fail. Both
mutations are caught. `make check` with `SDS_TEST_DATABASE` on `sds_test_hq_w_479` ends with
`all checks: passed`, with 9,057 tests collected and 9,057 passed (base: 9,047). `origin/main` had nothing
new to merge. `code-standards risk` answers `normal`.

## The question

`/code-review` found one document the handoff doesn't list. The package docstring in
`src/sds/orchestrator/__init__.py`, lines 36 to 40, says:

> The Warden may close a request that came to them, until it's cancelled or closed; closing stopped
> work isn't built.

After this change, the Warden may also close stuck work, so the sentence no longer says what the code
does (build quality 7). The handoff's stop point says to ask before a file outside the listed ones
changes, and this file isn't listed.

May I change that one sentence, in the docstring only, to the following?

> The Warden may close a request that came to them, or work that SDS raised as stuck, until it's
> cancelled or closed; closing stopped work isn't built.

If the answer is no, I'll leave the file as it is and list the stale sentence under concerns in the
report.

## Also from the review, decided without asking

The review also suggested rewording `CantClose.DIDNT_COME_TO_THE_WARDEN`'s text to mention stuck work.
HQ's choice 1 keeps its name and text unchanged, so I'm not making that change.
