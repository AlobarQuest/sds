# What an app needs before it's onboarded

`sds-readiness` reads a clone of an app's repository and, if the app is deployed, its address. It says whether SDS
serves an app of this kind, what each feature needs, and drafts the file [`sds-onboard`](onboarding.md) takes. It
needs no instance, landlord, or credential, so run it before the client has any of them.

It's step 3 of [onboarding a client](onboard-a-client.md), which has the whole path in order.

## Run it

From a checkout of this repository, after `uv sync --frozen`:

```sh
git clone https://github.com/<owner>/<repository> <clone>
.venv/bin/sds-readiness --clone <clone> --out <a new folder> --address <the app's host>
```

- **Clone it afresh.** The files are read as they are in the folder, so one you changed is read as changed. A clone
  that's on another branch, or has commits of its own, is refused.
- **`--address`** is the host alone, such as `app.example.com`. Leave it out for an app that isn't deployed.
- **`--out`** can't be in the clone. A draft that's there already is never written over.

**For an app SDS is to take over,** run this before you [propose it](onboarding.md#an-onboarding-that-takes-over-an-app-that-already-runs),
with `--address`. Deploy and Migrations go by these same checks at that moment, and the client approves them once, as
they're found then. What the app lacks then is off after the move, until a correction the client approves.

It only reads. It changes nothing in the clone, runs nothing in it, and follows no link out of it. It sends the
app's address the instance's own three reads: the running commit, the health check, and whether plain HTTP is
redirected to HTTPS.

## Read its answer

The last line is JSON, with each answer and how many questions the draft has.

| Exit | What it means |
|---|---|
| 0 | SDS serves this kind of app. Each feature can still have something to do |
| 2 | SDS can't serve this app as it is, and `readiness.md` starts with why. Or what you gave is refused, nothing is written, and `reason` says why |
| 3 | Whether SDS serves this kind of app couldn't be checked, and `readiness.md` starts with why |

**`readiness.md`** has a part for each feature: passed, failed, or couldn't check, with what to do about each thing
that isn't passed. Fix those in the app, clone it again, and run this again. Migrations never passes for an app of a
kind SDS can't serve, since it needs npm's files too. A lock file SDS can't use, such as one with no
entry for a direct dependency, fails the kind of app, Update, and Migrations. Expect some couldn't check however ready the app is, because a
clone can't say:

- what the default branch's protection requires, which only GitHub knows;
- which checks run on the branches SDS pushes, which `sds-onboard` finds out by pushing one;
- whether the checks hold a production secret;
- which databases the app has;
- whether an app that's there already is on the landlord's list.

It also names the settings the app reads, and any settings file in the clone. It never gives a value.

**`footprint.toml`** is the draft. Each value says in the comment above it where it was found. A path found in the
app's code is one the code names, so check that the app serves it there. Each `["?"]` is a question, asked in the
comment above it:

1. Put the answer in place of `["?"]`. `sds-onboard` refuses the file while one is left.
2. Take out the parts the comments say don't apply, such as `[creates.app]` for an app that's on the landlord's
   list already. For an app SDS is to take over, take out `[creates]`'s app and databases, and add
   [`[takes_over]`](onboarding.md#an-onboarding-that-takes-over-an-app-that-already-runs).
3. Give the file to `sds-onboard` as it is. Its form is in `src/sds/members_and_directives/onboarding_file.py`.

## What Node apps most often lack

[Samples to copy](onboarding-samples.md): a health address, a running-commit address, a Dockerfile, and a checks
workflow.

**A Dockerfile has to build without BuildKit,** since the landlord builds a member's app with Docker's classic builder
([what it can't use](onboarding-samples.md#a-dockerfile)). One that needs it fails Deploy, and the report names the line.
One that can't be judged, such as one longer than 65,536 characters, is couldn't check. This holds for an app SDS is to take over too. A member already onboarded
isn't affected.
