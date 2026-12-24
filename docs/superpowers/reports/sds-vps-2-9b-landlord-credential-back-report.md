Outcome: done

# A replaced instance gets a new landlord credential with no person there

## Built
- **One home** (`deploy/server/kit_credential.py`): the kit and the put-back pass share the code that has the landlord make a credential, places it, and removes the first copy.
- **The pass** makes one only for an instance that holds none, by the ID of each container it checked. A known one is left. An unknown one is left and said. With the landlord missing, stopped, failing at its start, or left alone, it makes nothing and answers couldn't check.
- **A cut-off pass** leaves the first copy at `<client>.first-credential` in the landlord's container. The next pass, or the kit, places that same one while the landlord knows it, then removes it.
- **The pass's line** has `made`, a new credential by name, and `removed`, a copy it removed, beside `client`.
- **The stored copy is gone:** the `landlord_credential` setting, its placed secret, its use, its tests, and its text on the pages. The kit refuses a file that still has the line, with `secrets.landlord_credential: nothing declares it`; a test holds that, and the release page says to drop it.

## Checks
- `make check`: `all checks: passed`, 23,759 tests collected and passed, on the last commit before this report. The checks other than the tests ran again with the report in.
- The stand-in landlord now runs the real `issue_credential` on its files, and the landlord's own check (`who_is_asking`) judges the placed, the old, and another client's credential.
- Three deliberate breaks of the new code (never using a first copy, using an unknown one, replacing an unknown one) each failed a test.
- `/code-review` (high): 5 nits, 4 fixed. Left: a failure's reason names the landlord's container by its ID, which Docker's commands take too.
- `code-standards risk`: `high-risk` (secrets), so `vendor-review` ran: Claude and Codex finished, agy off by configuration. 3 findings, none reproduced by a test, none changed in code; all are the first three concerns.
- Nothing ran against real Docker, Coolify, or Bitwarden: fakes only.

## Concerns
- **Codex rates this high:** when a credential is placed but its first copy can't be removed, and the instance is replaced before a pass removes it, the new container gets that same credential, not a new one. It's the same client's, and the failed removal is said each minute. It follows from the handoff's rule that a known first copy is placed. Telling the two cases apart needs a kept note of what was delivered.
- **Codex, medium:** if the landlord makes one and the pass is cut off before it reads it, that pass's line has an empty `made`. The pass that places it names it.
- **Claude, low:** a command that outlives its 60-second limit, waiting for the hashes' lock, could change the hash after a later pass placed another. The pass then says the credential is unknown until the kit runs.
- Between a person's rotation and their run of the kit, the pass answers failed, since the instance's credential is unknown. The page says so.
- The Standards section covers everything this touched.

## My calls
- The kit still removes a copy a person made at the documented path; the pass never touches it. The page already has the kit do that.
- The credential goes in after the files from Bitwarden, so a slow landlord takes none of the time Bitwarden is given. It doesn't wait on Bitwarden's answer.
- `made` names it both in the pass that made it and in the one that places it, so a cut-off pass can't hide it.
- The release page says to keep the old Bitwarden secret until the way back is ruled out, since the last release's kit reads it.
- `dev-coolify-secrets-and-settings.md`: one row now names the pass.

## Rules followed
- 5, 6, 9, 10, 27, 36: don't apply; no work's stage, acceptance, or roll back changes.
- 11, 28: nothing is added to the record; the pass's line names the client.
- 12: one client's credential changes; a test holds that another client's hash still works.
- 14, 15: the same code for every instance; the kit's run stays repeatable, and a second changes nothing.
- 18: the landlord makes it, with its own command, for that client alone.
- 19, 26: no new access or path between containers.
- 21: a cut-off pass is finished with the same credential, a failing place makes no other, a second pass does nothing.
- 23: the value goes from file to file; a test looks for it and its hash in lines, arguments, output, and the last-result file.
- 30: a first copy is used only when the landlord knows its hash.
- 33: no image or dependency changes.
- 35: the stop goes back first; an instance whose stop can't be settled gets nothing.

## Standards followed
- Code Brain 3: one JSON line on stdout, with two more fields.
- Code Brain 4: each failure becomes the pass's reason; none is dropped.
- Code Brain 5: no value or hash in any line.
- Infra Brain 591-593: no token in a file, in history, or inline; the secrets check passed.
- `STANDARDS.md` and `CLAUDE.md`: followed, with no suppression comment and no disagreement found.
