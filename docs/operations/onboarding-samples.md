# Samples for an app SDS will serve

What Node apps most often lack when [the readiness report](onboarding-readiness.md) is run on them. A person
copies these into the app and changes the names, the port, and the start command to the app's own. SDS doesn't
add them. [What each address has to answer](dev-test-member.md#what-makes-it-a-member-sds-can-update) is on the
test member's page, whose whole app is another example.

## A health address and a running-commit address

`sds-addresses.js`, for an app whose server is `node:http`'s or Express's. It replies to the two paths and says
whether it did, so the app handles every other request as before. It reads the commit from the setting
`SOURCE_COMMIT`, which the Dockerfile below gives it. With no commit it answers 503, which SDS reads as couldn't
check, never as a commit. In an app whose npm manifest says `"type": "module"`, name it `sds-addresses.cjs`, and
take it in with `import addresses from "./sds-addresses.cjs"` and `addresses.answered`.

```js
const COMMIT = /^[0-9a-f]{40}$/;

function answered(request, response) {
  if (request.method !== "GET") return false;
  const path = request.url.split("?")[0];
  if (path === "/health") {
    response.writeHead(200, { "Content-Type": "text/plain" });
    response.end("up\n");
    return true;
  }
  if (path === "/running-commit") {
    const commit = process.env.SOURCE_COMMIT || "";
    if (!COMMIT.test(commit)) {
      response.writeHead(503);
      response.end();
      return true;
    }
    response.writeHead(200, { "Content-Type": "application/json" });
    response.end(JSON.stringify({ revision: commit }));
    return true;
  }
  return false;
}

module.exports = { answered };
```

Call it first, before any redirect or login:

- With `node:http`: `if (answered(request, response)) return;` as the first line of the server's handler.
- With Express: `app.use((request, response, next) => answered(request, response) || next());` before the other
  routes.

SDS deploys an app and then reads its health to decide whether to go back. If the app can't work without its
database, have `/health` answer 503 when the database doesn't answer.

## A Dockerfile

The image is pinned by its digest. Coolify gives the running app its commit as the setting `SOURCE_COMMIT`. For an
app it also builds, it can give the commit as the build argument too. The landlord's own builds get no build
argument, so a step can't count on one. If the app has a build step, add it before `ARG SOURCE_COMMIT`, and leave out
`--omit=dev` if the build needs it.

The landlord builds it with Docker's classic builder, so it can't use what needs BuildKit: `RUN --mount` or any
other flag of `RUN`, `COPY --link`, `--chmod`, `--parents`, or `--exclude`, a heredoc (`<<EOF`), `ADD` of a Git repository, or the
`TARGETPLATFORM` kind of build argument. The readiness report names the line.

Never run a migration in it: SDS runs those itself, when it releases.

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

Beside it, `.dockerignore`, so that no secret file or local install is copied into the image:

```text
.git
.env
.env.*
node_modules
```

## A checks workflow

`.github/workflows/checks.yml`. It runs on a push to any branch, which SDS's branches need. It uses no secret. If
the app's tests need one, give them a value made for tests alone.

```yaml
name: checks
on:
  push:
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

Then, on GitHub, have the default branch's protection require the check `test`, with no person's review.
