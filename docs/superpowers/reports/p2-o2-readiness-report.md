Outcome: done

# p2-o2-readiness: onboarding's readiness checks

## What changed
- **`members_and_directives/readiness.py`**: the result. `ReadyFor` (Update, Deploy, Backups, Migrations), `Missing(what, added_by)` with `AddedBy` ("onboarding creates it" / "added outside SDS"), `Unread(what, reason, status)`, `FeatureReadiness` (the answer must agree with what it lists), and `Readiness` with `.on` and `.missing` (each item once).
- **`members_and_directives/readiness_checks.py`**: `readiness_of(footprint, creates, readers)` and the reader protocols.
- **`modules/github`**: `GitHubReader.file_at(commit, path)` (a root file at a commit: the answer, not there once the commit is proven, or couldn't check); `GitHubReader.protection(branch)` (rule and required checks, read whole; `branch_rule` now shares the GETs); `CouldntCheck(reason, status=)` and `GitHubAnswer.status`, so a read's couldn't check holds GitHub's HTTP status. It never holds the body.

## The module's contract (for the next piece)
`readiness_of(footprint: Onboarded, creates: frozenset[str], readers: Readers) -> Readiness`. `creates` holds the landlord's names of the app and databases onboarding will create. It must be a subset of the footprint's app and databases, or it raises `ValueError`. `Readers` holds four things. `repository` has `default_branch`, `default_branch_head`, `file_at`, and `protection`; a `GitHubReader` fits. `landlords_list.on_the_list(name) -> Answer` gives couldn't check, never raises. `running_commit(host, path)` and `health(host, path)` call the existing modules' readers. The result lists Update and Backups always, and Deploy and Migrations only for a footprint with `[deploys]`. A feature not listed is off. For each feature, failed means a readable item is missing; otherwise couldn't check means something couldn't be read; otherwise passed. Couldn't check can still list missing items, such as the app onboarding creates. `Readiness.on` is the features that passed. `Readiness.missing` is the list to put before the client. Nothing is stored or sent.

## Checks
- Tests: 65 new tests collected (readiness 38, GitHub reads 27), plus new cases in GitHub's `test_rule_25`/`test_rule_30`. `tests/modules/github` and `tests/members_and_directives/readiness`: 2163 passed.
- Broader run (release, verify, modules, make, intake, fakes, checks): 6322 passed. 17 errors were PostgreSQL tests with no local database. 1 failed: `test_make_check::test_the_clean_tree_is_passed`, which runs the whole suite inside itself and so needs that database too. CI runs the full suite.
- lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text, secret names: all passed.
- `code-standards risk`: normal. `/code-review` (medium) found 3 nits. I clarified the landlord reader's contract. The other two are calls below.

## Calls
- Update's "checks run in CI" means the default branch requires at least one check, read from its protection. That is what Verify needs (`member_checks_call` gives couldn't check with no required check). An unprotected branch is failed, not couldn't check, so I added `protection()` instead of using `required_checks()`, which gives a 404 there.
- Migrations is checked only for an app that deploys, as the footprint allows migrations only there. With no `[migrations]` it fails with a missing item. The command itself is already refused by `footprint.Migrations` if the npm module doesn't declare it, so readiness doesn't check it again (one home).
- A database onboarding creates is couldn't check plus "onboarding creates it", the same as the app (HQ's call for the app). Not failed.
- A running-commit read that fails is couldn't check with no missing item: the module can't tell an absent address from an outage. A health address that answers other than 200 is failed.
- A footprint with `npm = false` fails Update and Migrations with "the footprint naming npm".
- A `Dockerfile` that's a directory or a symbolic link is couldn't check, not missing, following the reader's rule-30 strictness.
- No Change Manager item: none of the four features needs it.

## Concerns
- `reader.py` was already about 770 lines and is now about 830, more than one sitting (build quality 3). This predates the change. Splitting it is its own piece.
- I wrote the GitHub rule 25/30 test additions after the reads they cover, not before.

## For HQ
- The status reaches `GitHubAnswer`, but not the station's call replies, and not Verify's member-checks alert. `member_checks_call.reply` keeps only `TOLD` reasons. To get "GitHub answered 403" into that alert, a later piece should add the status to that reply and to `TOLD`/`SaysWhyError`. That's in `modules/github` and `verify`. I left it out to keep this change small.
- The command (the later piece) decides where `creates` and the landlord's list come from.

## Rules followed
- 4, 5, 6: no new door and no stage. Readiness runs beside the flow, for the onboarding command.
- 11, 28: nothing is written. The command records the result.
- 18, 23, 24: no credential is handled. GitHub's token stays in the reader and is scrubbed from reasons. A status is a number, never a body.
- 21: every read gives an answer, and nothing waits. Running it again is harmless (reads only).
- 25: the new reads are GETs on the one repository. A root file name that could leave the root sends nothing (`test_rule_25`).
- 30: GitHub's replies are checked (type, path, checks agree). A landlord-list answer that isn't one of the three is couldn't check (`readiness/test_rule_30.py`).
- 35: readiness doesn't act, so the stop isn't in play. The command is gated.
- Build qualities: three answers everywhere, and couldn't check never passes (2). Item text and lock file name have one home (1). Small parts (3). Typed contract checked by `FeatureReadiness` (4).

## Standards followed
- Code Brain 3: no logging added.
- Code Brain 4: no new swallow. Couldn't check is the third answer, raised and turned into it as before.
- Code Brain 5: reasons hold fixed words and a status, never a body or token.
- Infra Brain 2, 591-593, BWS handling: no secret, env file, or token touched.
- Low-RAM host: I ran the touched areas locally and left the full suite to CI.
