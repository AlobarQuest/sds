Outcome: done

# One repeatable kit that puts SDS on a server

## What I built
- **`deploy/server/kit.py <settings file>`** makes the firewall's boot service, the client's three networks, the landlord, the record, the instance, and Change Manager for one named client. Each step looks before it acts, so a second run changes nothing. A step that needs a person names it and exits 4. `--check` changes nothing.
- **The reserved range** is checked first: taken or couldn't check stops the run with nothing made.
- **One landlord network per client**, held by the landlord and that client's instance alone. `networks.sh` and the shared network are gone.
- **Limits** are on all four containers, and the landlord counts them toward the client's share (`[clients.<client>.standing]`). The example, with a launch, the probe, and the test member's app, fits 2 processors and 3 GB.
- **`images.yml`** pushes one image at a time, up to 4 tries each, then fails the job.
- **Runbooks:** new `server-run.md`; the dev run now uses the kit, and `deploy/dev/` keeps only `verify.py` and its example.
- **#35's domain tests:** uppercase, trailing dot, port, path, and comma list are refused on the landlord's creates.

## Checks
- **`make check`, its parts run side by side: all passed but one test, which this loaded machine kept from finishing whole.** lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text, and secret names passed. So did every test but `test_the_clean_tree_is_passed`, which runs `make check` again in a copy. Its first run was couldn't check on `types` alone (pyright was killed for lack of memory); its second failed on one timing test in `test_secret_files_check.py` alone (32.4 times against a limit of 31.6), which this change doesn't touch and which passed in its own part. The pull request's `Check` run is what settles it.
- The kit's tests: 207 passed, against a fake Docker, Coolify, and Bitwarden.
- The record's SQL ran through real `psql` on a local PostgreSQL. `shellcheck` and `systemd-analyze verify` are clean.
- `/code-review`: 7 findings, all fixed; for the boot rule, the fix is only that it's tried again (concerns).
- `code-standards risk`: high-risk. Vendor review: complete, Claude and Codex, agy off by configuration. Codex gave 5 findings, all rated high: 4 fixed with tests, 1 open (the boot rule). The Claude seat was this change's author and found none. Neither review was run again on the fixes.

## Concerns
- **Nothing ran against a real Coolify or Docker.** This machine has no Docker. Coolify 4.7.13's behaviour is read from its source, so watch the first run line by line.
- **The landlord's Coolify adapter was wrong for 4.7.13**, and I fixed it: a database create answers 201, not 200, and an image's digest must be sent as its bare hex.
- **The dev server's by-hand run must be undone before the kit runs there.** The kit reads its old networks as taking the range. Undoing it deletes the test client's record.
- **What's left: a second client on one server.** The kit stops, changing nothing, when the landlord already serves another client.
- **HQ's call: if the firewall rule fails at boot, Docker still starts**, and members' apps can reach the server's own addresses until a retry, every 10 seconds, works. Making Docker wait would stop everything else on a shared server.
- **After any deploy of the instance, Change Manager, or the landlord, the kit must run again**, since Coolify's new container has none of the placed files. A new instance's stop holds again until a person clears it.
- **Most rule tests were written after the kit's code**, not before; only rule 15's came with it.

## My calls
- The kit is Python, not shell: it reuses the landlord's adapters, settings readers, and Bitwarden store.
- Files are placed in the container after each deploy, not mounted, so no secret stays on the server's own disk and nobody adds a mount by hand.
- Coolify destinations are a person's step: its API makes one only with a new network, outside the range.
- The kit never moves a standing part to another image or other limits: that is a release's work.
- A secret already placed is never replaced: a rotation may have placed a newer one.
- The landlord's commit comes from its image, so the kit doesn't give it.
- `[Unit]` is a words-check exception: systemd requires it.

## Rules followed
- 3: the kit refuses to move a standing part to another image; only a release does that.
- 5, 6: don't apply; no stage changes.
- 11: doesn't apply to the kit, which writes no entry on the record.
- 14: a server differs only by its settings file and secrets.
- 15: one command and one file; tests cover a second run and a resumed one.
- 17: a release's order isn't touched; the kit creates only.
- 18: only the landlord holds the hosting credential; the instance asks it for Change Manager.
- 19: neither private part has a domain, a route, or a network it shares with a member's app.
- 20: every bad setting is named, never with its value, before anything is made.
- 21: every wait and command has a time limit, and every step can run again.
- 23: secrets go on standard input or in a placed file only.
- 26: two made-up clients' instances share no network.
- 28, 29: the kit runs migrations only on a record that isn't whole yet, and removes no row.
- 30: every reply from Coolify, Docker, Bitwarden, and `ip` is checked before use.
- 32: limits only narrow the share; a file that can't be read is refused.
- 33: every image is refused unless pinned by digest.
- 35: a new instance starts with the stop held; the kit never clears it.
- Build qualities: every check gives one of three answers (2), code and docs the kit replaced are gone (6), and the tests run the kit whole (5).

## Standards followed
- Code Brain 3: every line is one JSON object on stdout.
- Code Brain 4: every caught error gives an answer with its reason, or has an inline justification.
- Code Brain 5: no secret, token, header, or body is printed; a test checks it.
- Infra Brain 2, 591-593: the settings hold Bitwarden IDs only; the kit's token is a root-only file outside the repository.
- Infra Brain 3: every image is pinned by digest; a tag is refused.
- Infra Brain 6: migrations run as a kit step, never at an image's build.
- Infra Brain 212: Change Manager's public domain is HTTPS; the instance and the landlord have no domain.
- STANDARDS.md: no new suppression comments.

Outcome: done
