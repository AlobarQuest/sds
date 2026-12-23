Outcome: done

# The landlord answers for its own health and sends a heartbeat (part 1 of 2)

## What was built

- `/health/ready` also gives `docker_replies`, `coolify_replies`, `reaper`, and `disk`, each passed,
  failed, or couldn't check, beside `firewall`, `list`, and `coolify`. It asks no vendor.
- Docker and Coolify are each asked on a thread of their own (`health_checks.py`, `docker_ping.py`).
- A heartbeat to the self-hosted Healthchecks (`heartbeat.py`): success, `/fail`, or nothing.
- Five settings with ranges and defaults, and the placed file's path. The kit, its example, the
  compose file, and the operations pages have them.
- Every log line has `part`: `landlord`.

No ask reads the new checks. What refuses asks is unchanged.

## Checks

- On `main`, four tests of the faults failed: the health answer stayed 200 with Coolify gone and with
  Docker gone, each health request asked Coolify, and no log line named the landlord. Nothing there
  sends a heartbeat.
- `make check`: `all checks: passed`, exit 0, on this change with its report in place.
- `/code-review`: four points, all dealt with. The risk check says `normal`, so no vendor review.
- The placement command's shell part was run on a local folder: mode 0400, and a second value replaces
  the first. No real server, Docker, Coolify, or Healthchecks was used.

## Concerns

- `reaper.py` is on the "Not yours" list. `reap_every` has one new optional argument, called when both
  its passes finish. `every` catches a pass's error, so nothing outside could tell a finished pass.
- `reaper` passed means the passes run. One thing a pass can't remove is in the log alone.
- The kit refuses an older settings file until the five settings are added. It also doesn't change a
  standing service's compose file, so a landlord an earlier kit made has to be made again.
- With under 5 GiB free, the kit's last wait times out, with the reason in the landlord's log.
- The disk is read on the state volume, so it's Docker's storage only while volumes are kept there,
  Docker's default. No mount was added.

## Calls

- Docker or Coolify not replying is failed, so it alerts at once. A question never sent, or refused
  outright (such as a 401), is couldn't check.
- When one check failed and another couldn't check, the failure is sent, as `combine` ranks them.
- The heartbeat covers every check in the health answer, the older three too.
- `heartbeat` in the answer doesn't change the status, or no kit run could finish before it's placed.
- A person places the address by one command. The kit doesn't, since the address isn't in Bitwarden.
- Only a 200 with the body `OK` counts as taken.
- "Not set up" is logged once until it changes, not at each beat.

## Rules followed

- 5, 6, 9, 11, 28, 36: don't apply. No stage, record entry, or rollback changes.
- 12, 18: no instance gets a secret, and the hosting credential stays with the landlord.
- 20, 32: a setting outside its range refuses the start by name (`health/test_rule_32.py`).
- 21: a failed send is logged, and the next beat sends again (`health/test_rule_21.py`).
- 23: the address is in no log line, error, or reply (`health/test_rule_23.py`).
- 25: a beat goes to the one placed address, by a permit for it alone. Nothing is deleted.
- 30: Docker's, Coolify's, and Healthchecks' replies are checked (`health/test_rule_30.py`).
- 35: the Warden's stop is untouched. The landlord's health acts on nothing.

## Standards followed

- Code Brain 3: the same JSON lines on stdout.
- Code Brain 4: each caught error is logged or kept as an answer, with a comment that says so.
- Code Brain 5: no secret, address, or body is logged.
- Infra Brain 3: no image tag was added.
- Infra Brain 6: no migration was added.
- Infra Brain 2, 591-593: no secret is in a file. Tests make theirs when they run.
- STANDARDS.md: no suppression comment was added.
