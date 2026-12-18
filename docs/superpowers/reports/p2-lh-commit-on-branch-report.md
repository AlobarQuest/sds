Outcome: done

# LH: the landlord deploys and migrates only a commit on the app's branch

## What changed
- **Branch check** (`src/sds/landlord/on_branch.py`):
  - The deploy and migrate asks take the app's repository and `git_branch` from Coolify, never from the instance.
  - The repository must be on the client's list.
  - GitHub's compare (`/compare/{branch}...{commit}`, with the landlord's own App token) must answer `identical` or `behind`, with the commit as the merge base.
  - `ahead` or `diverged` is refused `403 {"refused": "commit_not_on_branch"}`.
  - Any other reply, or a read that fails, raises `VendorFailed` and gets `503` couldn't check. Nothing is deployed, fetched, built, run, or journaled.
- **One read for migrations:** a migration takes the branch from the same Coolify read it builds from (`AppSource.deployed_from`). A deploy reads it through `Hosting.app_branch`.
- **Adapters:**
  - `Coolify.app_branch`
  - `GitHubCode.is_on_branch`
  - `Docker.labelled_images`
  - `build_image(labels=…)`
  - `Client.repository_named`
  - `answers.off_branch`
- **Image leak** (`src/sds/landlord/left_images.py`):
  - Migration images are now labelled at build with kind, client, and commit.
  - A new reaper pass runs at start and on every reaper pass after. It removes an image labelled and named as a migration's own when no live run (`migrating`) owns it and no container of its run stands. It names each image in a log line first.
  - It holds the client's lock, which a run also holds while it claims its name.
  - A failed read or remove is logged by name, and the pass goes on.
  - `reaper.reap_every` runs both passes. The launch code isn't touched.
- **Instance side:**
  - `Refusal.COMMIT_NOT_ON_BRANCH`, and `refusal_among` in `landlord_replies`.
  - `landlord_deploy` and `landlord_migrate` accept exactly their own refusal sets (`DEPLOY_REFUSALS`, `MIGRATE_REFUSALS`).
  - Release already gives a refusal out as stuck, with `stuck_on` naming the reply that holds the refusal (D-143). New tests prove this for both calls.
- **Docs:** `docs/operations/landlord-migrations.md` covers the check and the image pass.

## Checks
- **Static checks:** lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text, and secret names all passed locally. I ran them one at a time because `make check` runs the full suite, which the memory note rules out on this host; CI runs it.
- **pytest, touched areas:** `tests/landlord`, `tests/identity_and_secrets`, `tests/release`, and `tests/modules/secret_store` gave **5591 passed** (the count collected). The new files (`tests/landlord/on_branch/`, `migrate/test_on_branch.py`, `migrate/test_left_images.py`) hold 47 or more tests.
- **Risk:** `high-risk`, matched on the paths of the `identity_and_secrets` landlord files.
- **`/code-review` (high):** no important findings and 5 nits. I fixed 3: a compare `status` that isn't text, one failed inspect stopping the image pass, and migrate's double read. The other 2 are below.
- **Vendor review:** Claude and Codex ran, and agy was off by configuration; no seat failed.
  - Codex's high finding was reproduced: the branch checked and the source built came from two Coolify reads. A repro test failed on the code before the fix. Fixed by one read.
  - Codex's medium finding is cited, not fixed: the image pass shares the reaper's loop. It's in concerns.

## Concerns
- **Reaper timing:** the image pass runs in the same loop as expiry. A slow Docker delays the next expiry pass by the image pass's calls. This is bounded by the few migration images, and `reap` itself stalls the same way on a hung Docker.
- **Not run live:** Coolify's `git_branch` and `git_repository` read, and GitHub's compare, haven't run against the dev Coolify. A `git_repository` that isn't `owner/name` makes every deploy couldn't check, as it already did for migrations.
- **Apps with no branch:** a deploy of an app with no git branch, such as the Change Manager image app, is now couldn't check. Asking such an app to deploy a commit had no meaning before either.
- **Old images:** images built before this change carry no label. The pass doesn't find them, so remove them by hand.
- **A GitHub 404** (commit or branch unknown) is couldn't check, not a refusal, so Release retries and then alerts instead of going stuck.

## For HQ
- **Stuck lines:** `src/sds/release/deploy.py` `REFUSED_LINE`, `src/sds/release/migrations.py` `REFUSED_LINE`, and `src/sds/watch_and_report/revert_deploy.py`. The stuck line reads the same for `not_on_the_list` and `commit_not_on_branch`; only the reply named by `stuck_on` tells them apart. If the Warden wants the reason in the line, add `answer.refusal.value` there. Release is outside this handoff's files.
- **Edits outside the listed files:**
  - `landlord_replies.py`: the `Refusal` enum is the single place every refusal is defined.
  - `tests/fakes/docker/conftest.py`
  - `tests/landlord/creates/conftest.py`
  - The refusal count test in `tests/identity_and_secrets/landlord/test_github_token.py`

## My calls
- **GitHub 404:** a compare that answers 404 is couldn't check, not refused. A failed read is never a pass, and it's never a refusal it can't prove.
- **Where the compare lives:** on `MembersCode`/`GitHubCode`, beside the tree and blob reads it shares a token and `_get` with, so `Landlord` needs no new field.
- **Image pass:** in a new `left_images.py`, called from `reap_every`, so `reap`'s launch code is unchanged.
- **Branch names:** checked with `landlord_create_app.is_a_branch`, the shape the landlord creates apps with.

## Rules followed
- **5:** the check is at Release and the landlord, and nothing goes back to Decide.
- **6:** each outcome is a reply that Release records: started, done, refused, or couldn't check.
- **9:** a commit off the branch never deploys or migrates.
- **10:** acceptance is unchanged.
- **11:** the record names the module's reply, and the landlord logs the client.
- **18:** the branch and repository come from the landlord's own hosting and list, and the instance sends no branch.
- **21:** the check runs before the journal, so a retry checks again. The image pass is safe to repeat.
- **23:** no token or value is logged, and reasons hold no vendor text (the `MARKER` tests).
- **25:** each left image is named in a log line before its remove (`test_rule_25_a_left_image_…`). Only images the landlord labelled and named are touched.
- **27:** the commit put live is the one checked.
- **28:** the record is only added to.
- **30:** the Coolify and GitHub replies are checked before use (`tests/landlord/on_branch/test_rule_30.py`).
- **35:** the Warden's stop is unchanged.
- **36:** the hold on a rolled-back change is unchanged.
- **Build qualities:**
  - BQ2: a failed read is couldn't check, never a pass.
  - BQ1: one home for each refusal set and for the branch shape.
  - BQ7: the docs are updated.

## Standards followed
- **Code Brain 3:** JSON log lines go to stdout through `log`.
- **Code Brain 4:** each catch logs and says why it isn't swallowed.
- **Code Brain 5:** no token, header, or body is logged.
- **Infra Brain 2 and 591–593, and BWS:** no secret, env file, or token was added. The secret scan passed.
- **Memory:** only the touched areas' tests were run locally.
