Outcome: done

# One bad thing stops only itself

## What was built

1. **Login keys** (`identity_and_secrets/published_keys.py`). Keys of kinds SDS doesn't use are skipped, and the rest are kept 5 minutes. A token naming an unkept key causes one fetch, at most once in 30 s. A failed fetch is couldn't check and never kept. A malformed key of a used kind, or no usable key, still refuses.
2. **A work that can't be shown** is one line, "It can't be shown here.", in the shape an unread work has. The others still show. Its id is logged only when it has no secret's shape. A work with an unreadable entry isn't named either when its readable entries, or a notice's name, say it's another client's.
3. **`sds-migrate-record`** exits 1, naming each right the running role isn't meant to have and whom it comes through, and takes none away. Rights it can't read are exit 3. The migrations stay applied.
4. **Deleting a held work** is refused until its hold is lifted, inside the deletion's transaction. An unreadable hold is couldn't check, and nothing is deleted.
5. **`WorkDeleted`** (who, when, how many entries) is read and never written. The last-release check now covers `record/` too, but for the two files that read each kind.
6. **Settings** that name an app the record doesn't know refuse the start, naming both. Unreadable members are couldn't check. A Bitwarden address the account can't use refuses by its setting's name.

## Checks

- `make check`: `all checks: passed`, on this branch merged with `main` at `32ba804a`: 24,587 tests collected, 24,587 passed. It ran as CI runs it, in 4 parts and the other checks, then combined. `many_works/` in both places keeps its limits.
- Three earlier whole runs failed. The first found two tests: `intake/test_add_a_request.py`, reordered here, and the proof that runs the suite in a copy, which hit its 600 s limit. In the others, this machine's test database ran out of connections, then memory ran out.
- `/code-review` found 3 things: one is fixed, and two are concerns below. The risk check says `high-risk`, so the vendor review ran three times (Claude and Codex finished, agy is off by configuration), before the merge. Of its 6 findings, 4 are fixed and 2 are left, both under concerns.
- Failing first: each new test ran against `28b7e98a`'s code and failed for its point, and the review's fixes failed without the fix. Points 3 and 4 ran on PostgreSQL 18 here; CI uses 16.
- Assertions changed because behavior did: a read refused whole is now one line (`record/pages/test_the_pages.py`, `record/reading/` (3 files), `web/client_paths/reading/test_the_read_route.py`, `members_and_directives/rotation/test_the_record.py`, `intake/exposure/test_the_read.py`); a second token check fetches nothing, so `intake/test_add_a_request.py` has its failed fetch first (`identity_and_secrets/test_rule_26.py`); one encryption key beside good ones is skipped, so that case holds it alone (`test_rule_30.py`); `delete_work/conftest.py` lifts its holds. Kind counts and one moved call site were updated.

## What the second pull request must change

Once a release that reads `WorkDeleted` is out and `last_release.toml` is written again: `work_deletion.delete_shown` adds one `WorkDeleted` (the Warden, `deleted_at`, `entries` = rows deleted) under `works_deleted_work(client)`, in the deletion's transaction, with the client's name passed from the settings through `delete_work.py`. Replace `test_works_deleted.py::test_a_deletion_writes_none_yet`, and update the two docstrings and `docs/operations/delete-work.md`.

## Concerns

- The server kit (`deploy/server/kit_record.py`, `MIGRATED`) skips the migration command once the grants exist, so a second kit run doesn't check the rights again after exit 1 or 3. It isn't in this handoff's files. The kit should ask again.
- An unreadable work whose readable entries don't say whose it is keeps its name on its line, as before, and an existing test holds that. The vendor review would hide it.
- The record's own names take a place on a page and in the page count, as its backups already do.
- "Is it held" is also worked out in `orchestrator/held_updates.py`, which isn't this handoff's.
- The command names what a role holds. An admin option on a role that itself holds nothing isn't named, since it gives no reach into the record.
- No standard or rule here disagreed with the repository's `CLAUDE.md`.

## My calls

- With no keys kept, the next check fetches again, since a failure is never kept; checks at once share one fetch.
- A key for encryption, or for another real algorithm of its type, is of a kind SDS doesn't use; a made-up algorithm is malformed.
- A hidden work read alone stays couldn't check, because Change Manager refuses a reply that names another work.
- A setting may name an app once the record holds any entry about it, so an onboarding in progress counts.
- A hold is any `Held` round with no `Lifted`, even on closed work; other unreadable entries don't block a deletion.
- Making roles or databases, replication, PostgreSQL's own roles, server settings, and rights an extension gave count as rights beyond.
- The deletion entry leaves out the work's id, since an id can hold content.

## Rules followed

- 1, 2, 7, 8, 31, 5, 6, 15, 19, 33, 35: don't apply: no approval, house rule, stage, install, network, or stop changed. 14: the code is the same for every instance. 32: a settings check only refuses. 21: a work that can't be read is still told as unread, never left out.
- 9, 36: a held work's rows stay until the Warden lifts the hold. 11, 28: only the Warden's command deletes, and the running role is checked to only read and add.
- 12, 23: a hidden work's line names nothing, and no log holds a secret's shape. 20: a bad setting refuses the start by name. 24, 26: the keys fetch is one GET with no credential, and extra rights fail.
- 30: only a published, in-time key proves a login. 29: the kind is read one release before it's written.
- Build qualities: each fact has one home, each failure is failed or couldn't check, and each rule test came first.

## Standards followed

- Code Brain 3: JSON logs on stdout. 4: each `except` says why and gives the error on. 5: errors are named by type, never by text.
- Infra Brain 2: no secret in the change. 6: nothing migrates at image build.
- `STANDARDS.md`: followed, with no new suppression comment.

Outcome: done
