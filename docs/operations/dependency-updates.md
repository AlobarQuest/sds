# Merging the update pull requests for SDS's own dependencies

Dependabot opens them weekly (`.github/dependabot.yml`): the Python dependencies on Monday, the base
images on Tuesday, and the GitHub Actions on Wednesday, each kind with one pull request open at a
time. Nothing merges one unattended.

## Who merges

An interactive SDS HQ chat session, when the Warden asks for it. HQ's unattended cycles merge only
their own workers' pull requests, so an update pull request waits for a session.

## How

1. Take them one at a time. Merge one only when `Check` passed at its head commit, and merge that
   commit: `gh pr merge <n> --squash --match-head-commit <head>`.
2. When a merge leaves another in conflict, comment `@dependabot rebase` on it and wait for its new
   `Check`.
3. A `Check` that gave couldn't check because the tests ran past their time limit says nothing about
   the update: run it again once nothing else is running.
4. uv is named in four places, and Dependabot moves them in separate pull requests: the `uv` image
   in `images/base/Dockerfile` with the base images, and `uv_build` in `pyproject.toml` with the
   Python dependencies. The `uv version` check fails on each. Move uv by hand in one pull request of
   your own: the image line (Dependabot's tag and digest), `uv_build`, and the `version` of each
   workflow's `setup-uv` step. Merge it when `Check` passes, then close Dependabot's pull requests
   that it replaces, naming yours.
5. Close an update that can't be taken with the reason in a comment. For the base image's Python,
   `.github/dependabot.yml` already ignores a new minor or major version.
