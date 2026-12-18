Outcome: done

# O4: the Warden's separate way to delete a work's rows (rule 28)

## What changed
- `src/sds/record/delete_work.py`: the command `python -m sds.record.delete_work --settings <file> --password-file <file> --work <id>`. It reads the instance's settings and the owner's password from a file. It logs what it will delete: the work, its first entry's kind and name, its rows by kind, and the total. It asks the Warden to type the id back, then answers passed (0), failed (1), refuses to start (2), or couldn't check (3).
- `src/sds/record/work_deletion.py`: the deletion, in one transaction as the owner. It locks `record.entries`, checks the rows are the ones shown, and turns the guard off with `ALTER TABLE … DISABLE TRIGGER refuse_change`. It deletes that work's rows, turns the guard back on with `ENABLE ALWAYS`, and checks that it refuses a change, in a savepoint, before the commit. Anything else undoes the whole transaction. After the commit it checks the guard again. `record.member_entries` is never touched.
- `src/sds/make/launch_calls.py` `launch_work`: a launch's start now names its work as `<id>@<first entry's time, UTC>`, so a work that comes back under a deleted work's id gets new launch names. The landlord, `launch_name`, and `launch_names` are unchanged, and there's no new landlord ask.
- `docs/operations/delete-work.md`: when to use the command, what it prints, and how to read its answer.

## Checks
- `make check` (`SDS_TEST_DATABASE` = a throwaway trust-auth PG 18 cluster at `127.0.0.1:5643/sds_test_hq_w_643`, under `/tmp/w643-pg`, still running): `all checks: passed`. 20,209 tests collected, 20,209 passed. Recorded failures: 0.
- CI on PR #284: `make check` passed (17m59s), and the three image builds passed.
- After a final rewording: `tests/record` and `tests/make` gave 1,788 passed; ruff check and format are clean.
- New tests: `tests/record/delete_work/` (18), plus 1 in `tests/make/stage/test_the_stage.py`. They cover:
  - it deletes exactly one work's rows and keeps the other work's and the member's;
  - the guard refuses after a delete, after a failed one, and after a guard check that fails;
  - a wrong typed id, or rows that change after they're shown, delete nothing;
  - the running role can't turn the guard off, and the command run as it deletes nothing;
  - two works with the same id get different launch names.
- `code-standards risk`: normal. `/code-review` (medium): 1 important, 3 nits.
  - Important: works in flight at deploy (below).
  - I fixed one nit: the couldn't-check wording.
  - I declined the other two. An empty `entries` can't happen at Make. A password file with CRLF or an extra line end already refuses to start, through `SecretValue`.

## Concerns
- **Deploy order.** A work that already has a launch start in its round when this ships reads its earlier start reply as not its own, because that reply names the plain id. It asks again under the new name, and the old launch stays until the landlord's time limit. Step 6 wipes test work first, so ship it with no work at Make.
- **Other names that repeat for a deleted work's id.** I didn't change these, because they're outside this handoff.
  - `backup_call.ask_id_of(work, database)`: a recreated work's backup ask gets the old ask id, so the landlord gives the old backup's reply and dumps nothing new. Release would take a stale backup as fresh. This one matters.
  - `migrate_call.ask_id_of(work, commit, database)`: only repeats if the merged commit is the same.
  - `round_branch(work, round)`: the round's branch name repeats. If the old branch is still on GitHub, the round's write meets it.
- The handoff's example, "the id of the round's first entry, from the identity sequence", doesn't exist: `record.entries` has no identity column, and a delete resets `number`. I used the first entry's time instead. It repeats only if a recreated work's first entry lands on the same microsecond as the deleted one's, which needs the clock to go back.
- The command imports the instance's settings reader (`sds.instance`) from the record area, as `sds-migrate-record` does from the other side. No check forbids it.

## My calls
- The command is in `delete_work.py` and the transaction in `work_deletion.py`, so each part does one job. Rule 28's test checks that only these two hold or reach the guard's off switch.
- `DISABLE TRIGGER` inside the transaction, since `ENABLE ALWAYS` beats `session_replication_role`. It's transactional DDL, so a rollback restores the guard.
- A work with no rows is failed, with no prompt, so a mistyped id never reads as "passed".
- Rows that changed between being shown and the delete are failed, with nothing deleted (rule 25).
- An `OperationalError` during the transaction is couldn't check: a commit cut off may or may not have landed, and running the command again shows which.
- The typed id is prompted on stderr, so stdout stays JSON lines.
- `<id>@<UTC ISO time>` goes in the start's `work`: the landlord fingerprints it, so no landlord change or redeploy is needed.

## Rules followed
- 5: no stage flow touched; the command is outside the flow.
- 6: no stage skipped or changed.
- 11: the command is the Warden's, run by hand. It writes no entry, because the rows it acts on are deleted.
- 12: it touches only the one instance's record, with that instance's settings.
- 18: no landlord change. The launch name still comes from the landlord's own fingerprint.
- 20: bad settings refuse to start, naming the problems (exit 2).
- 21: running it again is safe; it shows what's left. The same work always gives the same launch name.
- 23: the password comes from a file into the connection's parameters only, never into argv, the environment, or a log line (tested).
- 25: it logs what it will delete before deleting, deletes only those rows, and refuses if they changed (tested).
- 28: only the Warden's command can turn the guard off, for one transaction. The guard refuses after it and after a failure. The running role can't (tested). The existing rule 28 tests pass.
- 30: the typed id must match exactly; the work id comes from the Warden's own argument.
- 32: no setting widened.
- 35: not touched. The command doesn't act on any lane, so the Warden's stop still outranks everything.

## Standards followed
- Code Brain 3: every line is one JSON object on stdout, through `configure_logging`.
- Code Brain 4: each catch says why it isn't swallowed, and its error type is logged.
- Code Brain 5: no secret, address, or statement text is logged; errors are named by type alone.
- Infra Brain 2, 591-593, and BWS handling: no secret in git. The password is read from a file at run time.
- Memory: I ran the touched areas first and the full suite once, through `make check`.

## For HQ
- `src/sds/record/__init__.py` docstring, a line to add under "Gives out": "The Warden's separate way to delete one work's rows, a command no operational part calls (`delete_work`)."
- I suggest a follow-up handoff: give `backup_call.ask_id_of` (and `migrate_call.ask_id_of`) the same first-entry time, using `launch_work`'s rule.
- Stop the throwaway cluster when you're done with it: `/usr/lib/postgresql/18/bin/pg_ctl -D /tmp/w643-pg/data stop`.
