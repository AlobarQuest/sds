Outcome: done

# What onboarding shows the client is written in full

## What I built

- **The list** (`last_release.toml`) is written again for `17d0ddd2`, from that release's own code. `asks.json` is unchanged: that release sends each ask in the same shape. `/v1/role-password` stays, though it doesn't send it, since the test needs an ask for each path.
- **`creates`, `unread`, and `replaces` are written** by `OnboardingProposed.of`, and `READ_AHEAD` is empty.
- **What's created is what was approved.** A file that differs from the proposal in a branch, port, or limit is proposed again, and creates nothing until that one is approved.
- **A member can be corrected back to an earlier footprint** (A, B, A), since `replaces` makes it a new proposal.
- **A refused proposal isn't asked again by itself.** A proposal that differs from an earlier one only in what couldn't be read, or why, is the same one. Something refused as missing that can't be read now is couldn't check.
- **Settled words.** The readers name some of what they read by its commit, which changes at each push. The checks now give each unread item a name of their own, such as "the default branch's head".
- **The page** says "It replaces the onboarding you approved before, whose fingerprint is ...", in the form the page gives its own fingerprint. The rest was right with entries this code writes.
- `docs/operations/onboarding.md` says what's true now.

## Checks

- `make check`: `all checks: passed`, with 23,792 of 23,792 tests passed. A first full run failed on the test that a secret in any text of a member's entry is refused: it didn't know `unread` is free text. The record did refuse it; the test now covers `unread` and the branch.
- The running release's own code read two entries written by this code, one with all three fields, each under its own fingerprint.
- An entry with the body and name that release writes is read here, and keeps its fingerprint. A test holds it.
- Code review: four findings. One is mended (a file refused as missing, then unread). Two are now said in the operations page, and one is the first concern below.
- The code-standards risk check says `normal`, so no vendor review.

## Concerns

- **A create that was made keeps its first values.** If a database is created, the app's create fails, and the file's limits then change, the client approves the new limits, and the landlord answers with the database as it was made. The record doesn't hold which creates were made, so the command can't tell. The operations page says so. A fix is the landlord's: refuse a held name asked for with other values.
- The page can't give the date the replaced onboarding was approved: neither the content nor the instance's reply holds it.
- The network an app or a database goes on isn't in the proposal, so a change of it alone isn't proposed again. The landlord refuses any but the client's own.

## My calls

- What couldn't be read never makes a new proposal, even when the item itself differs. It's a little stricter than the handoff: a read that fails now and then would otherwise ask the client again. Which features come on doesn't depend on it.
- A proposal is compared with every earlier one over the same onboarding in force, not only the last. So a refusal holds after another file was proposed.
- One written before these fields, which creates something and is open or approved, is proposed again: the client never saw the branch, port, or limits. A refused one stays refused, also when only a limit changed, because it doesn't say what the limit was.
- `creates` is written also when it's empty, so the page says nothing is created. Its databases are in the footprint's order, so the file's order there doesn't matter.
- I edited `page_text.py` for the page's one sentence.

## Rules followed

- 1, 2: nothing is created or in force without the client's approval of that exact proposal. Tested.
- 7: only the client answers; a refusal isn't asked again for the same facts. Tested.
- 8, 24: don't apply; no house rule or exposed secret is touched.
- 31: the branch, port, limits, and the onboarding replaced are in the fingerprint approved. Three new rule tests.
- 4, 5, 6: don't apply; no lane or stage changed.
- 21: running it again at each step still adds and creates nothing twice. Tested.
- 30: Change Manager refuses content whose fingerprint doesn't cover it. Tested with an entry this code writes.
- 11: each proposal still names the Warden who ran it. Tested.
- 28: a step back is a new entry, and none is changed. Tested.
- 29: the three fields were read by the last release before this writes them, and there's no migration. The check fails for each field when it's taken off the list. Tested.
- 23: the record refuses a secret in `unread` or the branch, as in any other text. Tested.
- 3, 17, 35: don't apply; no release, instance, or stop changed.

## Standards followed

- Code Brain 3: the command's line is still one JSON line on stdout.
- Code Brain 4: no new caught error.
- Code Brain 5, Infra Brain 591-593: no secret or token in a log, a file, or a commit.
- `STANDARDS.md`: no new suppression comment.
