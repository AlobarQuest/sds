Outcome: done

# SDS's own dependencies are watched and updated

The fault was confirmed on `main` (642a9b1) first: no update job, no advisory check, and the Python image's digest written ten times in six files.

## Built
- **Updates** (`.github/dependabot.yml`): Dependabot, weekly, for Python dependencies (uv), base images, and actions. Small Python updates share one pull request, and so do the actions. No auto-merge.
- **Known vulnerabilities** (`src/sds/checks/advisories_check.py`, `.github/workflows/advisories.yml`): every locked dependency is checked against osv.dev, weekly and on each pull request. It answers passed, failed (dependency, advisory, fixed version), or couldn't check. Only passed is green.
- **One home** (`images/base/Dockerfile`): the Python and uv images, each with tag and digest. The three Dockerfiles take them as build arguments with no default, the `Images` workflow gives them, and the server kit reads its probe's image there. The runbooks point to it.
- **Image pins check:** accepts a build argument only when the home gives that image and no `ARG` has a default. An unpinned image still fails, in the home too.
- **Two updates the new check asked for:** `cryptography` 49.0.0 to 50.0.0 and `pyjwt` 2.13.0 to 2.15.0. Without them this pull request, and every later one, would fail it.

## That Dependabot can move the home
Read from Dependabot's published source; nothing was run.
- It reads and rewrites `FROM <image>:<tag>@sha256:<digest> AS <stage>` lines, moving tag and digest together. It doesn't read `COPY --from=`, so uv has a `FROM` line of its own.
- For a digest with no tag it takes the digest of `latest`. So the home needs a tag, and the check fails without one.
- The tag `3.12.16-slim-trixie` already names a newer digest than ours in the registry, so expect a Python image update early. I left the digest as it was.
- **Only a real run shows:** that GitHub accepts the file, that the pull requests open and touch only the home, that the `*python` ignore matches the image's name, and that a failed weekly run reaches the owner.

## Checks
- `make check`: `all checks: passed`, 21,283 tests.
- The advisory check against the real osv.dev: failed before the two updates, naming each advisory and fix; passed after (42 locked dependencies). Tests cover its three answers and replies of the wrong shape.
- `/code-review` (medium): four nits. Three fixed; the fourth is the point on accepted advisories, under Concerns.
- `code-standards risk`: `high-risk` (CI files), so `vendor-review` ran: Claude and Codex finished, agy off by configuration. Codex found that the `Images` build step didn't itself refuse an unpinned base image. Reproduced with three failing tests, then fixed. The review wasn't run again after that fix.
- Not run here: a real image build (this machine has no Docker). The build step's script ran against a stand-in `docker`; CI builds the three images.

## Concerns
- **A server's settings file with an `images.probe` line is now refused.** Delete that line before the kit's next run. `server-run.md` says so.
- **No advisory can be accepted.** One with no fixed version keeps every pull request's check failed until a fix is out. Devon may want a dated, approved list, as the exception text check has.
- **The weekly alert has two limits, as I understand GitHub:** it notifies whoever last changed the schedule, and it turns off schedules in a public repository after 60 days with no activity. I didn't check either against its documentation.
- **Not watched, moved by hand:** the Claude Code CLI, the Node image Make's launches start from, the tests' PostgreSQL image, the uv version the workflows install (now in two workflows), and `uv_build`, which `uv.lock` doesn't hold.
- The Standards section doesn't cover which advisory source to use.

## My calls
- osv.dev, asked by our own code: a ready-made tool's exit code can't tell failed from couldn't check. It sends only public names and versions.
- The check isn't in `make check`: it needs the network, and its answer changes with no change here.
- The image's Python stays on 3.12, the version the tests run on; Dependabot ignores its minor and major updates.
- uv's image moved to the home too, since it was copied three times.
- The settings table's row says `<digest>` and names the home; its test fills it in.

## Rules followed
- 3, 17: an update is a pull request here; it reaches an instance only as a release, in the usual order.
- 5, 6, 11, 28, 29, 35: don't apply; no stage, record, stored data, or stop changes.
- 21: a check that can't get its answer fails its job, and running it again is safe. The 60-day limit is under Concerns.
- 23: no secret is used or added.
- 30: OSV's reply is checked for shape, count, and text before use; anything else is couldn't check. No workflow puts a pull request's text in a shell.
- 33: every image and action is still pinned by digest or commit.

## Standards followed
- Code Brain 3: no log is added; the check prints its answer to stdout, as the others do.
- Code Brain 4: each caught exception becomes an answer or a refusal, with its reason inline.
- Code Brain 5, Infra Brain 2 and 591-593: no secret in a file, in config, or printed.
- Infra Brain 3: no `:latest`.
- `dependency-updates`: Dependabot. `ci-gate`: unchanged; the advisory job is beside it.
- `STANDARDS.md` and `CLAUDE.md`: followed; no suppression comment, and no disagreement found with a rule.
