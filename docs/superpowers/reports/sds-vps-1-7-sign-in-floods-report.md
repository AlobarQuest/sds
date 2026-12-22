Outcome: done

# Report: sign-in and health floods can't lock people out of Change Manager

Branch `hq/sds-vps-1-7-sign-in-floods`, from `bf7b4b9`.

## What I built

- **Pending sign-ins** (`pending_sign_ins.py`, `sign_in.py`, `sign_in_routes.py`): the state, nonce, and PKCE
  verifier are sealed in the `__Host-` state cookie, encrypted and authenticated (Fernet, from `cryptography`,
  already a dependency). The server keeps no list. The key is random, made in memory at start, one for each way in.
  The callback refuses a cookie it can't open, one older than 10 minutes by the time sealed inside, or a state that
  doesn't match, and clears the cookie on every outcome.
- **Credential check** (`credential_check.py`): one check at a time, its answer kept 5 seconds. Asks that wait hold
  no thread. An ask with `Cache-Control: no-cache` gets only a check begun after it. The rotation's ask sends that
  (`instance/change_manager_check.py`), so an answer from before the switch can't pass it.
- **`/health/live`** (`instance/web/every_application.py`) needs no worker thread, for the instance too.
- **Rate limit** (`landlord/coolify.py`): a newly created Change Manager's proxy labels allow each address 120
  requests a minute, with a burst of 60. They also serve each domain over HTTPS with its certificate and redirect
  plain HTTP. Other applications' create bodies are unchanged.

## Checks

- At `bf7b4b9`, 1,001 of 2,001 begun sign-ins were refused; with 60 slow credential checks asked, 40 ran at once
  and `/health/live` gave no answer in 3 seconds.
- `tests/change_manager/test_floods.py`: a sign-in after 2,000 begun ones succeeds; live answers with every worker
  thread busy; 100 credential asks run one check on one thread.
- CI's `make check` on PR #291: `all checks: passed`, with 20,599 tests. Here, on a busy machine, `make check` was
  stopped twice from outside, so I ran its tests in three parts and its other checks apart. All passed but one test,
  where pyright ran past its time limit; the types check passes when run alone.
- Reviews: `/code-review` found nothing that must be fixed; one of its fixes is in. The risk check says `high-risk`,
  so the vendor review ran too: Claude and Codex finished, agy is off by configuration. It kept two issues, both
  reproduced and neither fixed. Codex rated both high; they're the next section's first two.

## Concerns

- **A sealed sign-in can be sent back more than once** in its 10 minutes, as HQ accepted: each callback asks the
  login service again, which takes a code once. Each holds a worker thread while the login service answers, so many
  at once can slow the pages when it's slow; `/health/live` still answers. Limiting how many run at once is a
  follow-up.
- **Release the instance no later than Change Manager.** An older instance doesn't ask for a fresh check, so its
  rotation could be given an answer up to 5 seconds old, and pass a value that Change Manager didn't take.
- **The labels haven't been run against a real Coolify or proxy.** The tests read them as text. They follow Coolify
  4.7.11's published source.
- **A Change Manager already running isn't covered** by the rate limit, and **a changed domain needs the labels
  written again**, since Coolify no longer manages them.
- The labels are for Traefik, and name Coolify's default certificate resolver, `letsencrypt`. A server on Caddy, or
  with another resolver, needs other labels.
- The limit counts the address that connects. Behind a CDN, that's the CDN's address, shared by many people.
- Follow-up: make the kept time (`KEPT_SECONDS`) and the rate limit (`REQUESTS_A_MINUTE`, `REQUESTS_AT_ONCE`)
  settings. They're named constants now.

## My calls

- `change_manager_check.py` and `every_application.py` weren't on my list. Each needed a small change: the first or
  a kept answer could pass a rotation, the second or live can't answer when threads are busy.
- Asks wait for their turn instead of being refused, so a rotation still gets its answer.
- The labels leave out the compression Coolify adds by default; Change Manager's pages are small.

## Rules followed

- 1, 2, 5, 6, 7, 8, 11, 24, 28, 31, 35: don't apply; nothing here decides, approves, moves work, writes the record,
  or touches the stop or an exposed secret.
- 21: nothing waits on a full list; a sign-in can be started again at any time.
- 30: the cookie and the callback's state are checked before use; anything else is refused.
- 12: each Change Manager makes its own keys, and shares none.
- 23: no state, nonce, verifier, or key is logged or shown; `test_rule_23.py` now holds the cookie to that too.

Build qualities: couldn't check is still its own answer, kept and given as itself; nothing dead stays.

## Standards followed

- Code Brain 3: no new log lines; the existing JSON logging is unchanged.
- Code Brain 4: the one caught exception, a cookie that doesn't open, says why inline. It isn't logged, as the
  sign-in logs nothing: the refusal is its answer.
- Code Brain 5: nothing logs a cookie, code, or token.
- Infra Brain 591-593 and the BWS standards: no secret in a file, in git, or in configuration.
- `STANDARDS.md` and `CLAUDE.md`: followed; no new suppression comments, and no disagreement with a rule found.
