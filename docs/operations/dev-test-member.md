# The dev run's test member

The member the [dev Coolify run](dev-coolify-run.md) passes one Update work through: a small npm
repository, `AlobarQuest/sds-devtest-member`, of the test client `devtest`, with one outdated
dependency, an app that deploys and reports its running commit (D-142) and its health (D-154), and
one required check. Step S4 of the runbook makes it from the files below.

## What makes it a member SDS can update

- **One outdated dependency:** `ms`, pinned to `2.0.0` while the registry's latest is `2.1.3`. It
  has no dependencies and no install scripts, so the install in Make's launch needs nothing more
  (D-164). Update work moves it to the latest version.
- **A running commit:** `GET /running-commit` answers 200 with a JSON object holding the one field
  the model names (`COMMIT_FIELD` in `src/sds/instance/build_commit.py`) and the 40-character commit
  the app was built from. It answers 503 when the build gave none, which SDS reads as couldn't
  check, never as a commit.
- **A health address:** `GET /health` answers 200 while the app runs.
- **One required check:** the workflow's job `test`, which the default branch's rule requires, so
  Verify has a check to read (a member with none is couldn't check at Verify).
- **No SDS secret and no file that calls the instance** (rule 19).

## Its files

npm's manifest, `package.json`:

```json
{
  "name": "sds-devtest-member",
  "version": "1.0.0",
  "private": true,
  "scripts": {
    "start": "node server.js",
    "test": "node --test"
  },
  "dependencies": {
    "ms": "2.0.0"
  },
  "engines": {
    "node": ">=22"
  }
}
```

`server.js`:

```js
const http = require("node:http");
const ms = require("ms");

const COMMIT = /^[0-9a-f]{40}$/;
const commit = process.env.SOURCE_COMMIT || "";
const started = Date.now();

http
  .createServer((request, response) => {
    if (request.method === "GET" && request.url === "/running-commit") {
      if (!COMMIT.test(commit)) {
        response.writeHead(503);
        return response.end();
      }
      response.writeHead(200, { "Content-Type": "application/json" });
      return response.end(JSON.stringify({ revision: commit }));
    }
    if (request.method === "GET" && request.url === "/health") {
      response.writeHead(200, { "Content-Type": "text/plain" });
      return response.end(`up ${ms(Date.now() - started)}\n`);
    }
    response.writeHead(404);
    return response.end();
  })
  .listen(3000);
```

`test/ms.test.js`:

```js
const assert = require("node:assert");
const test = require("node:test");
const ms = require("ms");

test("ms reads a duration", () => {
  assert.strictEqual(ms("2s"), 2000);
});
```

`Dockerfile`, from the Node image the npm launch pins (`NPM_LAUNCH_IMAGE` in
`src/sds/modules/toolchain/launch_image.py`; rule 33). Coolify gives the commit as the
setting `SOURCE_COMMIT`, and to an app it builds as the build argument too:

```dockerfile
FROM node@sha256:bb1bfa8eeb0ecbb463fc52f1b689d147b73f53cc57ab6cf0d22eb27504e27070
WORKDIR /app
COPY . .
RUN npm ci --omit=dev --ignore-scripts
ARG SOURCE_COMMIT
ENV SOURCE_COMMIT=$SOURCE_COMMIT NODE_ENV=production
USER node
EXPOSE 3000
CMD ["node", "server.js"]
```

`.github/workflows/test.yml`, its action pinned by commit as this repository pins it:

```yaml
name: test
on:
  push:
  pull_request:
permissions:
  contents: read
jobs:
  test:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - run: npm ci --ignore-scripts
      - run: npm test
```

`.gitignore`: `node_modules/`.

The lock file is the one `npm install --ignore-scripts` writes from the manifest above; step S4
commits it with the rest.

## Its default branch's rule

`main` requires the status check `test` and nothing else: no pull request, so Release moves the
branch forward to the commit Verify checked ("How Release merges"). Step S4 sets it.

## Its footprint

The footprint is in onboarding's entry in the member's record, which the onboarding command
`sds-onboard` adds once the test client approves it (the runbook's S13b). It holds these, in the
shapes `src/sds/members_and_directives/footprint.py` gives:

| Part | Field | Value |
|---|---|---|
| Release part, `Deploys` | `app` | `devtest-member-app`, the landlord's name for its app |
| | `running_commit_host` | The app's host on the dev server, from step S9 |
| | `running_commit_path` | `/running-commit` |
| | `health_host` | The same host |
| | `health_path` | `/health` |
| Make part, `MakePart` | `repository` | `devtest-member`, the landlord's name for its repository |
| | `commands` | `("test",)`, the npm module's `npm test` (D-166) |
| Databases, `Databases` | `names` | None: the test member has no database. A member that has one gives the landlord's name for each, which house rule 5 backs up (D-171) |

Its toolchain is npm, and its version limits are none. Its GitHub repository is
`AlobarQuest/sds-devtest-member`. As the file the command reads (`onboarding_file`), with S9's host:

```toml
member = "sds-devtest-member"
owner = "AlobarQuest"
repository = "sds-devtest-member"
resource = "devtest-member"
npm = true
checks_hold_production_secrets = false   # its one workflow holds no secret
commands = ["test"]
# databases = ["<the landlord's name for each database>"]   # optional; the test member has none

[deploys]
app = "devtest-member-app"
running_commit_host = "<the app's host, from S9>"
running_commit_path = "/running-commit"
health_host = "<the app's host, from S9>"
health_path = "/health"

[creates]
instance_network = "sds-devtest-instance"
apps_network = "sds-devtest-apps"
change_manager = { port = 8000, cpu_millicores = 500, memory_mib = 256 }
```

Its `[creates]` names no app or database: the app exists (S9), and the member has none. The landlord
answers the Change Manager ask with the one the kit's ask created.
