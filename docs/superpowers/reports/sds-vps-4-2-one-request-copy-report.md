Outcome: done

# A member's code is copied in one request

The fault was confirmed on `main` (24f566c) first: a test that copies 3,000 files with three requests failed.

## Built
- **One archive** (`members_code.py`, new `commit_archive.py`): a copy asks for the tree, the archive's address, and the archive, however many files there are. Launches and migrations call `commit_tar` as before.
- **Checked against the tree:** every file's kind and git blob id must be the tree's. An extra or repeated file, a path a launch doesn't take, a hard link, a device, or a sparse file refuses the copy. Nothing is written while it's read.
- **Capped as it's read:** 144 MiB downloaded, 30,000 entries, and 128 MiB of files unpacked plus room for headers.
- **`.gitattributes`:** up to 32 files it leaves out or rewrites are fetched on their own, each checked by blob id. Past that, or with no `.gitattributes`, the copy is refused with a plain reason. A truncated tree is refused, as before.
- **Redirect:** the guard still follows none. It now gives the caller the address, as a secret. The adapter follows it once, over https, only to `codeload.github.com`, with no token of the landlord's.
- **Start's time limit:** `START_TIMEOUT`, 2,400 s. Its expiry is checked against when the reply came, because a slow start's launch would otherwise look as if it outlived its limit.

## Checks
- `make check`: **not green here.** It ended `all checks: couldn't check: tests`: pytest ran past its 1,500 s limit on a machine shared with other workers. Every other check passed.
- The same commit's whole suite, run in four parts: 20,904 passed, 2 failed. Neither is in code this changes. The full check still has to pass in CI.
  - `test_a_callback_giving_an_error_is_refused_and_says_nothing_of_it` fails only when `end_to_end` runs before `change_manager`, an order `make check` doesn't use. `change_manager` alone passes.
  - `test_rule_25_a_wrong_typed_id_deletes_nothing` failed once, then passed in four reruns. Its `rows` helper sorts by a column that's the same in every row, so the order isn't fixed.
- The archive reader against real `git archive` output: this repository's 2,176 files all matched; in a made-up one (a 100 MiB file, long and non-ASCII paths and links), only the files its `.gitattributes` changes differed.
- `/code-review` (medium): 6 findings. Five fixed; the sixth is the 32-file cap, under Concerns.
- `code-standards risk`: `high-risk` (secrets area), so `vendor-review` ran: Claude and Codex finished, agy off by configuration. 3 findings: two fixed (expiry checked too loosely; no test for a wrong blob), the third is the 32-file cap. I didn't write separate reproductions; each fix has a test. The review wasn't run again after those fixes.
- Not tried against the real GitHub, as the handoff says.

## Concerns
- **A file under "Not yours" changed:** `src/sds/instance/off_the_loop.py`. The runner's loop waited on each start, so a 40-minute limit would have kept it from reading the Warden's stop (rule 35). Starts now go off the loop as backups do, one at a time, in a slot of their own.
- **More than 32 changed files refuses every launch and migration of a repository.** `* text eol=crlf`, or an `export-ignore` on a large folder, does it. A migration counts only its own folder's files. Check members' `.gitattributes` before deploying.
- The landlord must be able to reach `codeload.github.com`. I found no egress list in this repository.
- The landlord holds the archive and its files in memory: about 270 MiB at the caps, for each copy.
- The standards section covers neither archives nor resource caps.

## My calls
- `MembersCode.contents` takes the commit and its tree in place of blob ids; only `commit_tar` calls it.
- The HTTPS sender's ceiling for a caller's own cap is 144 MiB; its default stays 16 MiB. The test that a caller can't raise the cap now holds that ceiling.
- `MIGRATE_TIMEOUT` goes from 4,200 to 5,400 s, to stay above the longest copy with every request tried three times.
- The caps and limits are constants, so there's no new setting.
- The end-to-end GitHub fake now serves archives, and refuses one asked for with a credential.

## Rules followed
- 5, 6: no stage or record line changed; a start's reply is still kept, even after a stop.
- 11, 28: doesn't apply; who acted and how the record is written are unchanged.
- 18: the token is still for the one repository, and stays in the landlord.
- 21: the start has its own limit, held above the landlord's longest by a test; asking again is safe.
- 23: the token goes only to GitHub's API; the archive's address is in no reason, repr, or log line.
- 30: the archive, its address, and each file are checked before use; one test for each refusal.
- 34, 37: doesn't apply; Verify's checks and the model's budget are untouched.
- 35: a start no longer holds the loop, so the stop is read on every pass.

## Standards followed
- Code Brain 3: no new log lines; reasons go through the landlord's JSON logs.
- Code Brain 4: each caught exception is raised again as a typed one, with a comment saying why.
- Code Brain 5: no secret, header, address, or body is logged.
- Infra Brain 2, 591-593: no secret in a file; test tokens are made up.
- `STANDARDS.md`: one job per module, no new suppressions.
