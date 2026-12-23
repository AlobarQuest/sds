Outcome: done

# The landlord runs with the least access, from pinned images

Each gap was confirmed on `main` first: four with a failing test, the others by reading it. One was
already closed: another permission in the token request fails `tests/landlord/test_rule_25.py` there.
The landlord's memory limit was there already, too.

## What I built

- **The landlord's container** has its image by digest, a read-only root file system, no capability,
  and no way to gain one. It writes to two volumes, its state and `/run/sds`. The kit reads its access
  and mounts back from Docker, and stops at one with more before it places a secret.
- **Launches** start only from an image `SDS_LANDLORD_LAUNCH_IMAGES` lists, by digest. The landlord
  doesn't start without that list, and the kit fills it in. Launches and probes have no capability.
- **GitHub:** the landlord's own reads of a member's code ask for `contents` and `metadata`, read only.
  The GitHub fake refuses what a token's permissions or repository don't allow (`access/`).
- **Coolify's version** is read at the landlord's start. Every ask is 503 until a tested one is read
  (`TESTED_VERSIONS`, 4.7.13), and `/health/ready` says which it is.
- **The client list:** a change is kept as the last good list, and a client's public name can't be one
  `served_here` lists. The example settings file has the two optional read schedules.
- **The image pins check** covers `image:` and `container:` keys in every YAML file, SDS images in
  `deploy/` and `docs/operations/`, `ADD` from an address, and installs no lock file drives.

## Checks

- `make check` on this change: `all checks: passed`, 21,978 tests. An earlier run failed two: one that
  needed the image pins check added, and a timing test this change doesn't touch, which passed alone
  and in the full run after. `main` then moved by one commit, merged in with two docstring conflicts;
  after it I reran lint, types, and the landlord's and checks' tests, and CI runs the whole.
- `/code-review`: no important finding; four small ones fixed.
- `code-standards risk`: `high-risk`, so `vendor-review` ran: Claude and Codex finished, agy is off by
  configuration, nothing dropped. Three findings fixed, each with a test: a list change that failed
  could come into use, the kit didn't check mounts, and a `container:` image on the next line wasn't
  read. The fourth is the first concern below. The fixes themselves had no second vendor review.

## Concerns

- A deploy of the landlord starts it with its secrets on the volume, before the kit checks it again.
  Docker puts files in a read-only container only on a volume, so the runbook says to run the kit then.
- Nothing ran in a real Docker or Coolify. Coolify 4.7.13's source was read for the version's reply and
  the compose keys it keeps.
- A landlord that an earlier kit made must be undone first, which deletes its state (`server-run.md`).
- A migration's container keeps Docker's default capabilities: the handoff names launches and probes.
- The instance's own reads still use the round's one token; `src/sds/instance/` and `modules/` aren't
  this piece's.
- The pins check reads text and knows a fixed list of installers; an image in a `docker run` line that
  isn't SDS's own isn't noticed.

## My calls

- `/run/sds` is a named volume, not a tmpfs: Docker can't put a file on a tmpfs from outside, and one
  would lose the secrets at a restart. Nothing the landlord does writes to `/tmp`, so it has no tmpfs.
- An untested version refuses every ask, and health is still served, so the reason shows. A version
  that passed isn't read again until the next start.
- A launch that stands is answered whatever its image, so a retry is safe; only a new one needs the list.
- I changed one line of `tests/fakes/github/test_the_protected_branch.py`, for the fake's new tokens.

## Rules followed

- 5, 6, 9, 10, 11, 27, 28, 34, 36, 37: don't apply; no stage, acceptance, record, or model work changed.
- 14: the launch images are a setting, and the tested versions are code, the same for every client.
- 15: the kit does all of it from the settings file; nothing new is typed.
- 18: an ask is still served for its own client alone, and none before Coolify's version is tested.
- 19: no network changed.
- 20: the landlord names `SDS_LANDLORD_LAUNCH_IMAGES` when it's bad, and doesn't start.
- 21: a retry of a start or of a list change is safe, and no ask waits on another's read of the version.
- 23: no secret is in a setting, a log, or a reason; each is still a placed file.
- 26: the container's access, no capabilities, and read-only tokens, each with a test.
- 30: Coolify's version is checked for its shape, and GitHub's reply for exactly the permissions asked.
- 32: a list of images that can't be read refuses; the setting only narrows what may start.
- 33: images by digest, held by the pins check and `tests/landlord/test_rule_33.py`.
- 35: the Warden's stop is as it was.

## Standards followed

- Code Brain 3: new log lines use the landlord's JSON log on stdout.
- Code Brain 4: each caught exception is answered as couldn't check or raised, with a comment.
- Code Brain 5: no log line holds a token, a header, or a body.
- Infra Brain 3: no `:latest`; the check refuses any tag alone.
- Infra Brain 6: no image build runs a migration.
- Infra Brain 2, 591-593: no secret in a file; examples are made up.
- `STANDARDS.md` and `CLAUDE.md`: no suppression comment; no disagreement with a rule found.
