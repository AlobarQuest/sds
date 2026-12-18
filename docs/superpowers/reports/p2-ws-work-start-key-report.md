Outcome: done

# Ask ids and round branches that don't repeat for a recreated work

## What changed

- `orchestrator/work_name.py` is the one home for "the work as SDS names it outside the record":
  `work_name(id, started)` gives `<id>@<first entry's time, UTC isoformat>` as a `WorkName`
  (`NewType`). `work_name_in(id, entries)` takes the time of the work's own first entry.
  `Given.work_name()` and the conveyor both use it.
- Backup, migrate, and restart `ask_id_of`, `round_branch`, `write_round`, and `RoundAsk.work` take a
  `WorkName`, so pyright refuses a bare id. `launch_work` is gone, and the launch's start uses
  `given.work_name()`. Callers are in Release (backup, migrations, restart), Make (stage, change),
  and `Given.round_branches`.
- The GitHub station's put named its pull request's branch from `Asked.work`, with no record to
  read. The conveyor now gives `Asked.work_name`, and a put asked without it is refused before
  anything is sent.
- The branch is a fingerprint of the name, so its form is unchanged (`sds/<20 hex>/round-<n>`) and
  no `:` reaches it. `a_round_branch` takes the new names and still refuses any other shape.
- The docstrings now say this: `record`'s has the `delete_work` line, and so do Release's, the
  orchestrator's, and each changed module's.

## Checks

- New tests: for each of backup, migrate, restart, and round branch, the same id with another
  first-entry time gives another name, and the same work gives the same name. There are also
  `work_name` tests (UTC, another zone, 1 µs apart, own first entry, none of its own), a branch
  delete check, and the station's refusal.
- `make check` with a throwaway PostgreSQL: lint, format, types, words, and every other check
  passed. Tests: 20,323 of 20,324 passed. The one failure, `test_the_clean_tree_is_passed`, copies
  the tree while running, and I edited files during that run. Run alone on the final tree, it
  passed. The touched areas with end-to-end, after the last fix: 6,818 passed. The cluster is
  stopped.
- Reviews: `/code-review` gave 4 findings: 2 are the cutover, 1 is fixed (one derivation of the
  name), and 1 is skipped (below). `vendor-review` ran Claude and Codex, with agy off by
  configuration: 3 findings, all the cutover, reproduced, none dropped.

## Concerns

- **Cutover.** A work started before this deploys and still in flight gets new names mid-work.
  Release re-asks a backup, a migration run, or a restart under a new ask id, so the landlord acts
  again; a migration whose reply was lost before the deploy runs again. The put's pull request and
  Watch and report's delete look for the new branch name. See "For HQ".

## Your calls

- One form safe everywhere: each outside name is a fingerprint of the `WorkName`, or the landlord's
  own name for a launch, so there's no second, branch-safe form.
- `WorkName` is a `NewType`, so the type checker holds every caller to the helper.
- The put's branch reaches the station by `Asked.work_name`, not by a new key in `put_call`'s ask.
  The put asks already in the record keep their shape, and `merged.py` still reads them.
- `Asked.work_name` stays optional. `Asked` is built in 14 test files and in `reply_check`, and none
  of them reach a put. The put refuses without it (tested).

## For HQ

- **Decide the cutover before this deploys where work is live.** The branch's form is unchanged, so
  the delete accepts an old name. But `Given.round_branches` works the name out again and doesn't
  read it from the record, so a pre-change round's delete would likely answer "already gone" and
  leave the old branch. Your call was that none are live outside test members. The options:
  deploy with no work between Make's write and its end, and delete the test members' old branches
  by hand; or have a later piece read each round's branch and ask id from the record's own entries.

## Rules followed

- 4, 5, 6, 11, 37: the flow, its stages and lines, the actors, and the budget are unchanged; only
  the outside names change.
- 21: the same work gives the same name every time (tested), so asking again stays safe.
- 25: the put acts only on the round's branch, and it refuses before sending when there's no name
  (tested). A delete still names its branch first.
- 30: no new outside input. Replies are still read strictly against the ask's name.
- 9, 10, 27, 34, 36: Verify, Release's put, fingerprints, and holds are untouched.
- 28: nothing edits the record. This work exists because of the Warden's separate delete.
- 18, 23, 24, 35: no credential moves, and a name is an id plus a time, never a secret.

## Standards followed

- Code Brain 3 and 5: no new logging, and nothing secret is in any name.
- Code Brain 4: no new exception handling. The station's refusal raises by name.
- Infra Brain 2, 591-593, and BWS handling: no secret, `.env` file, or token touched.
- Memory: the touched areas ran locally, and the throwaway PostgreSQL cluster is stopped.
