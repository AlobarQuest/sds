# Question: B6e, where the merged commit's image comes from (the handoff's stop point)

Worker W-628, branch `hq/p2-b6e-release-migrations` (no commits yet).

## What I found

- On the dev Coolify, a member app is a `dockerfile` build-pack application built from its GitHub
  repository (`docs/operations/dev-coolify-run.md` S9: `coolify_create_application_public(...,
  build_pack="dockerfile", ...)`; the landlord's own `Coolify.create_app` posts the same, with
  `instant_deploy: False`).
- The landlord's only way to get a commit's image from Coolify is `Coolify.deploy`: it pins
  `git_commit_sha` and starts a deployment (`GET /api/v1/deploy`). The image
  (`<app uuid>:<commit>`) is built inside that deployment, which then replaces the running
  container. Coolify's v4 API has no call that builds without deploying. The nearest things are
  deploy webhooks, which also deploy, and the "Docker Image" setting, which pushes the build to a
  registry, also during a deploy.
- So before the deploy, no image of the merged commit exists on the server. "From the merged
  commit's image" can't be met without deploying first. Per the handoff I've built nothing and
  invented no other source.

## Options I see

1. **The member's image is built from the merged commit by a pinned build the landlord runs.**
   The landlord fetches the commit's files (`members_code.GitHubCode`, as for a launch) and builds
   the member's Dockerfile through Docker's Engine API (`POST /build`). It then runs the migration
   command from that image, on the client's apps network, with the app's settings. This is a second
   image built from the same commit: it isn't byte-identical to the one Coolify builds at deploy,
   and the build runs member code (the Dockerfile's `RUN` steps) with the landlord's Docker access.
   This is the "another source" the handoff says not to invent.
2. **A build-only sibling app in Coolify.** For each member app, the landlord also creates a Coolify
   app with no domain, the same repository and Dockerfile, and no running role. "Deploying" it at
   the merged commit makes Coolify build `<sibling uuid>:<commit>`. The landlord then runs the
   migration command from that image. Coolify built the image from the merged commit, and the live
   app isn't touched. Cost: a second build per release, an extra resource per app on the client's
   list, and onboarding creates it.
3. **The member's image comes from a registry.** A build in CI pushes it by digest, and the member
   app becomes a `dockerimage` app (as the instance's is). Release then has the exact image before
   the deploy, and the deploy puts that same digest live (closest to rule 27). The build needs a
   workflow in the member's repository, or one SDS runs, plus a registry credential. That touches
   "the member's repository holds no SDS secret and no file that calls the instance" and changes
   onboarding.
4. **Change the order.** Deploy first, then run the migrations from the deployed image (or
   migrate at the app's start, Infra Brain lesson 1123). This contradicts D-172's "the run comes
   before the deploy … with nothing deployed" and needs a Warden decision.

My lean is option 2 for Phase 2: Coolify stays the one builder and nothing new holds a credential.
Option 3 is the long-run fit with rule 27. The choice changes what the model promises (D-172) and
what the landlord may do, so it's HQ's and the Warden's call.

## What I'd build either way

Steps 1–3 and 5 of the handoff don't depend on the image source: the toolchain's declared
migration command and the footprint's pick, Make's statement item, Verify's comparison, and the
caller. If HQ wants, I can build those first and leave the landlord's run and Release's call for
the answer.
