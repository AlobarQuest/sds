Outcome: done

# An alert when what runs isn't the approved release

## What I built

- `deploy/releases.toml`, the list of approved releases, empty but for a made-up example in a comment. A new `make check` check, `release list`, refuses a malformed list and any change to an entry already on `main`.
- The landlord's check (`running_release.py`): every 15 minutes it compares the pinned digest of its own container and of each client's instance and Change Manager with the newest entry.
- A time limit, 24 hours by default. When each part was first behind is kept in the landlord's state, and in the nightly copy of it.
- A second, optional heartbeat address. Success and failure go to it, with a body; couldn't check sends nothing. The kit places it, and the put-back pass restores it.
- Once a week, a log line and the next success's body say how many merges on `main` wait for a release.
- `docs/operations/releases.md`, and updates to four other pages.

## Checks

- `make check`: `all checks: passed`, 23,185 of 23,185 tests, with the tests in two parts at once. An earlier run, in four parts on a busy machine, failed: the type check ran past its 120 seconds, and one timing test of the secret files check came out over its ratio. Each passed when run alone, and neither's code is changed here.
- `/code-review` (high): five findings. Four fixed; the fifth is the first concern below.
- `code-standards risk`: high-risk, since it touches secret placement. Vendor review: the Claude and Codex seats ran, agy is off by configuration. Three findings, each reproduced by a failing test, then fixed; the tests stay.
- Nothing ran against a real server, Docker, Healthchecks, or GitHub.

## Concerns

- The list's shape is exact, and old entries can't change. A fourth image would need a change to the shape first, released to every landlord before the entry that uses it.
- With no entry on the list the check is couldn't check, so place the second heartbeat address after the first entry is merged, or its silence alerts.
- A landlord's service made before this change runs on the three settings' defaults. It has to be made again before the settings file can give one another value.
- The standards section doesn't cover GitHub's limit on requests with no credential: one count makes at most 111 requests a week, and one that's refused is said as not counted.

## My calls

- The list's check is in `src/sds/checks/`, not on the handoff's list of files: `make check` is the required check, so a separate workflow wouldn't stop a merge.
- The list's address is limited to a file on GitHub's raw host, so one setting also gives the repository and branch whose merges are counted.
- A part behind within its limit is success: silence would alert before the limit.
- The limit may be from 1 hour to 1 week. The 15 minutes between checks is a constant.
- Moving to another digest that isn't approved doesn't start the count again; only a new entry does.
- A list that lost an entry, or a damaged note, is couldn't check, so neither starts a count again silently.
- Going back to an earlier release is a new entry with the same commit.
- One commit of `main`'s own is one merge. A count reads at most 1,000 commits, and past that says it wasn't counted.
- A count not yet sent when a new entry arrives is made again for that entry, so that week can have two log lines.
- Empty is the default for the three new settings, so the kit still matches a service made before them.

## Rules followed

- 5 (one-way flow): doesn't apply. The check changes no stage, and nothing returns to one.
- 6 (every stage accounted for): doesn't apply to a stage. In its spirit, a part that can't be read is said as couldn't check.
- 21 (never waits silently): a mismatch past its limit alerts, over a restart too, and a beat that isn't taken is sent again (tests).
- 30 (what arrives is checked): the list and GitHub's replies are checked for size, shape, digests, and commits (tests).
- 11 (the record names who acted): doesn't apply. The check adds nothing to the record.
- 28 (only adds to the record): the record is untouched. The list is held to the same idea by `make check`.
- 29 (a release never loses the record): doesn't apply. No change to how the data is stored.
- 12 (a client's own secrets): the new address is the landlord's own. No instance holds it, and it's replaced alone.
- 18 (no instance holds the hosting credential): no instance gets a new ask or credential. The check reads over the landlord's own Docker socket.
- 23 (a secret goes from the store to its user): the address is in no command line, log line, body, note, or error (tests).
- 3 (an instance never changes its own code): the check deploys nothing. It only says what doesn't run the approved release.
- 17 (every instance ends on the same version): this check is what says when one hasn't. It doesn't set which client goes first.
- 20 (settings checked at the start): the landlord refuses to start on a bad new setting, and names it (tests).
- 32 (a setting only narrows): the time limit is held to the code's range and the address to one host; one that can't be read refuses (tests).
- 35 (the Warden's stop): untouched. The check starts no work for the stop to hold.

## Standards followed

- Code Brain 3: JSON log lines to stdout, through the landlord's log.
- Code Brain 4: each caught error is logged or is the reason of a couldn't check.
- Code Brain 5: no secret in a log line, and a reply's text is never repeated.
- Road `notifications`: the alert goes through the Healthchecks adapter to alert-hub.
- Infra Brain 3: an image not named by a digest is couldn't check; the list holds digests alone.
- Infra Brain 2, 591-593: no secret or Bitwarden token in a file; the example holds a made-up ID.
- code-standards STANDARDS.md: followed, and reviewed against.
- This repository's CLAUDE.md: followed. No suppression comment added.
