Outcome: done

# A readiness report and a drafted footprint for an app

## What was built

`sds-readiness --clone <folder> --out <folder> [--address <host>]` needs no instance, landlord, or credential. It writes two files:

- **`footprint.toml`**, a draft of the file `sds-onboard` takes. Each value says where it was found. One that wasn't found is `["?"]` under its question, which `sds-onboard` refuses. The Dockerfile and the app's checks are in its comments.
- **`readiness.md`**, whether SDS serves this kind of app first, then passed, failed, or couldn't check for each feature, with what to do.

The answers are the readiness checks that exist, run on a clone in place of GitHub. The last line is JSON; the exit is 0 (kind served), 2 (not served, or refused), or 3 (couldn't check). `docs/operations/onboarding-readiness.md` says how to run and read it, and `onboarding-samples.md` holds the four samples.

## Checks

- `make check`: `all checks: passed`, exit 0; 24,026 tests collected, 24,026 passed, 0 recorded failures. Only this line changed after it.
- 87 new tests: an app from the test member's own files, one with nothing, and ones SDS can't serve; the finished draft read by `sds-onboard`'s readers; each question left alone refused; the clone unchanged and no program started; npm's files malformed, too large, not text, or a link, a folder, or a pipe; secrets in no output. None touches a network.
- The samples' address code runs in Node, and its replies are judged by SDS's own readers. The workflow is parsed by a small strict reader in the test, since no YAML library is locked here.
- `/code-review` (medium): 7 findings, all fixed. The risk check: `normal`.
- Not run: a real app's repository, a real address, or a build of the sample Dockerfile.

## Concerns

- `reader.py`, `whole_file.py`, and `update_readiness.py` changed so a clone is judged by the same code: small functions were taken out of longer ones, with the same behavior.
- A path found is one the code names. A router can serve it under a prefix, so the draft says to check it. Paths that come from file names, as in Next.js, become questions.
- Update and Backups never pass here, and Deploy doesn't either: a clone can't say what they also need.
- Whether a folder's files were changed since the clone isn't seen, because no git command is run. The page says to clone afresh.
- `/code-review` was run before its findings were fixed, and not again.

## Calls

- A clone not at its default branch's head is refused: its files wouldn't be what SDS reads.
- No git command is run: a repository's own settings can name a program for git to run.
- `["?"]` marks a question: no key takes it, including the optional ones that a missing line would leave out unseen.
- "A kind SDS can't serve" is a manifest or lock file SDS can't use, which one with no entry for a direct dependency is. One dependency SDS can't update fails Update alone.
- `[creates.app]` is always drafted, with its limits as questions: whether SDS creates the app anew is a person's decision.
- The samples are one page, not a folder: the areas check takes no JavaScript or Dockerfile under `docs/`.
- The address's limit is 10 seconds a request, the server example's `read_timeout`.

## Rules followed

- 4, 5, 6: no work enters or moves; this runs before there's an instance.
- 11, 28: nothing is recorded. The footprint made for the checks is never stored.
- 14, 15: the draft is the file the one onboarding process takes; no instance differs.
- 19: SDS reads the app's address; the app is given nothing of an instance's.
- 21: each request has a time limit; a second run does no harm, and never writes over a draft.
- 23: settings and secrets are given by name only; a test puts secrets in each kind of file read.
- 24: a settings file in the clone is named, with what to do. No credential is changed here.
- 25: it reads the folder and the address it's given, and writes two named files. It deletes nothing.
- 26: it holds no credential.
- 30: files, git's own files, and the address are checked before use; what can't be is couldn't check or refused.
- 33: the sample image is pinned by digest and the action by commit.
- 35: it acts on nothing, so there's nothing for the stop to hold.

## Standards followed

- Code Brain 3: its log is one JSON line on stdout; the two files are its output for a person.
- Code Brain 4: each caught error becomes a refusal or couldn't check, with a comment saying so.
- Code Brain 5: no log line repeats an address, a path given, or an app's text.
- Infra Brain 2: the sample `.dockerignore` leaves env files out, and the report names any in the clone.
- Infra Brain 3: no image has a `:latest` tag.
- Infra Brain 6: the sample Dockerfile runs no migration, and says never to.
- Infra Brain 211: the branch is the clone's own default; the samples name none.
- `STANDARDS.md`: small files with one job each; tests of behavior; no suppression comment. One word exception was added, for the field the model names in the sample's reply.

Outcome: done
