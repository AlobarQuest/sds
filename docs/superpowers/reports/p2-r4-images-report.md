Outcome: done

# R4: the instance's and Change Manager's images

## What I built

- **`sds-change-manager`** (`src/sds/change_manager/run.py`): reads `--settings`, refuses a bad setting naming it, and serves the application with uvicorn 0.57.0 (pinned and hash-locked) on port 8000, with JSON logs on stdout and no access log. It refuses to start without a build commit. A refusal is one JSON line and exit code 2.
- **`GET /version`** gives `{"revision": <40 hex>}` (D-142). The field's name has one home, `sds.instance.build_commit.COMMIT_FIELD`, which the running-commit module now imports. `/health/live` already existed.
- **Images:** `images/instance/Dockerfile` and `images/change_manager/Dockerfile`.
  - Base image: python 3.12.16-slim-trixie, pinned by digest. uv 0.10.9 is pinned by digest too.
  - Built with `uv sync --frozen --no-dev --no-editable`. Runs as user `sds` (uid 10001), which alone can read `/run/sds` (0700).
  - The one build argument is `COMMIT`. It is checked as 40 hex and written to `/opt/sds/commit`.
- **`.github/workflows/images.yml`:** a pull request builds both images (`contents: read`). A push to `main` builds and pushes both to GHCR with `GITHUB_TOKEN` (`contents: read, packages: write`), tagged by the commit and never `latest`, and writes each pushed digest to the job summary.
- **The image pins check** (`src/sds/checks/image_pins_check.py`): a check in the checks foundation, wired into `make check`, with three answers. It fails on an unpinned `FROM`, `COPY --from=`, or `uses:`. The area check now allows `images/<name>/Dockerfile`.

## Paths each image reads

| Image | Settings | Placed files (D-168) | Build commit |
|---|---|---|---|
| instance | `/etc/sds/settings.toml` | `/run/sds/bitwarden-token`, `/run/sds/wardens-stop` | `/opt/sds/commit` (held, not read yet) |
| Change Manager | `/etc/sds/settings.toml` | `/run/sds/change-manager-credential` | `/opt/sds/commit` (read at start) |

## Checks

- CI on PR #228: `make check` ends `all checks: passed`, 17,557 tests collected and passed; both images built on GitHub's runner (`ubuntu-24.04`, since `CI_RUNNER` is unset).
- Locally, every check passed except tests. The database tests can't run here (no `SDS_TEST_DATABASE`); all the others passed.
- Code commit checked by CI: `b0b4258ebab8e15acb4689a7924db7502df2fae4`; this report is the only commit after it.
- `code-standards risk`: high-risk (ci: `images.yml`).
  - `/code-review`: one important finding, fixed: server lines now name an exception's type alone. Of the four nits, I fixed one (`FROM scratch`) and left three (`uses:` inside a `run:` block, `.dockerignore`, HEALTHCHECK).
  - `vendor-review` ran with Claude and Codex; agy is off by configuration. It kept four findings and all are fixed. Two reproduced: a backslashed comment hid a `FROM`, and a flow-style `uses:` was skipped. Two were cited: `packages: write` on PR runs, and pushes sharing one concurrency group.

## Concerns

- **New setting `instance_address`** in `change_manager/settings.py`, outside the handoff's "new files only". The caller needs its instance's host and no setting held it. The landlord's settings file for Change Manager must include it, as a host with no path.
- **Other edits outside the listed files:**
  - `sign_in_parts.py`: `/version` is a fixed path, so a callback can't be mounted there.
  - `instance/run.py`: its logging moved to the shared `instance/json_logs.py`.
  - `modules/running_commit/replies.py`: `COMMIT_FIELD` moved out so Change Manager stays light.
  - The `/version` field name keeps its existing `word_exceptions` entry, which now names the new file.
- The `push` jobs haven't run yet; they first run on the merge to `main`. The skipped push job is listed as `push ${{ matrix.name }}`; that's only how GitHub names a skipped matrix job.
- The instance doesn't read `/opt/sds/commit` yet; the image only holds it.

## Calls

- uvicorn without `[standard]`: fewer dependencies, and Change Manager needs no websockets.
- Port 8000, fixed in code (`PORT`), with `EXPOSE`. A test holds the two equal.
- The commit lives in a file, `/opt/sds/commit`, not an env var: a deploy can't override it.
- "commit", not "revision", everywhere except the D-142 field, because the model lists "revision" as a word not to use.
- The registry login goes in a per-job `DOCKER_CONFIG` under `runner.temp`, removed with `always()`. The digest is read from the registry (`buildx imagetools`).
- Two jobs, build (PR) and push (`main`), so the PR token can't write packages.
- The pins check covers every workflow and every Dockerfile, and fails closed on a `uses:` form it can't read.

## Rules followed

- 1, 2, 7, 8, 31, 5, 6, 10, 27, 36, 11, 28, 29, 12, 24, 17, 35: don't apply; no flow, record, approval, or Warden stop behaviour changed.
- 9: no earlier behaviour broken; the existing suites pass.
- 21: a start that can't proceed refuses at once with a log line, never waiting; the workflow has a 30-minute limit.
- 30: the settings file and the build commit are checked before use.
- 18: no image holds a hosting credential.
- 19: Change Manager calls its instance, never the reverse; the instance serves nothing new.
- 23: no secret in any layer, build argument, command line, or log. The GHCR token goes by stdin. Exceptions are logged by type alone.
- 26: each image runs as a non-root user, and only that user can read `/run/sds`. The PR job's token is read-only.
- 3: images come only from the workflow on `main`; an instance can't change its code.
- 14: both images are the same for every client; differences are the settings file and the placed files.
- 15: one repeatable build from a commit, with no typed input.
- 20: `tests/change_manager/test_rule_20.py::test_rule_20_the_entry_point_*`: a bad setting, a setting a part refuses, an instance address with a path, and a missing file each refuse and are named.
- 32: `instance_address` only narrows (an https host, no path); an unreadable file refuses.
- 33: `tests/instance/test_rule_33.py::test_rule_33_this_tree_pins_its_base_images_and_actions_by_digest_and_commit` runs the image pins check.

## Build qualities

1. One home each: `COMMIT_FIELD`, `COMMIT_FILE`, `PORT`, `PLACED`, and the logging processors.
2. The image pins check gives passed, failed, or couldn't check.
3. Small parts: the entry point, the commit reader, the logging setup, the check.
4. A contract that's checked: tests hold each Dockerfile's entry point, user, commit path, and build arguments, and the exposed port.
5. Tests prove the behaviour and they run.
6. Nothing dead: the instance's copy of the logging setup was removed.
7. Docs updated: README (the check, the images) and Change Manager's statement.
8. Rule 33 for the images is now checked by a machine.

## Standards followed

- Code Brain 5: no secret or request text is logged; there's no access log, and exceptions are named by type.
- Code Brain 4: every except either refuses with a log line or returns an answer, and says so.
- Code Brain 3: JSON logs on stdout, the server's own lines included.
- Infra Brain 1: images are built in Actions and pushed to GHCR.
- Infra Brain 5: no redeploy here.
- Infra Brain 6: no migration in any `RUN` step.
- Infra Brain 2, 591–593: no secret, no `.env`, and no BWS token in any file.
- Infra Brain 3: no `latest`; tags are the commit.
- Infra Brain 211: pushes only from `main`.
- Infra Brain 212: Change Manager's addresses are https settings; TLS is the proxy's.
- Roads: `make check`, lint and format, and tests written before code.
