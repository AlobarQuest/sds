Outcome: done

# B7: the landlord's onboarding asks — report

## What I built
- **The landlord's three create asks** (`src/sds/landlord/create_asks.py`): `/v1/create-app`, `/v1/create-database` and `/v1/create-change-manager`. Each acts only for the asking client and works from the landlord's own list. A network that isn't the one the kind goes on (apps, or instance for Change Manager), a repository not on the client's list, or a name another client holds (or the client holds as another kind) gets the one refusal (403 `not_on_the_list`). Limits past the share get 403 `over_share`. No share or no hosting listed gets 503. A repeat under a held name answers that resource (200), and nothing second is created.
- **The record of creates**: `journal.py` writes `created/<name>.json` just before Coolify is asked, then again with the uuid. `created.py` merges finished records into the client's list, so deploy, set and place reach a created app. The share in use is now standing launches plus created resources, and `launch_start` uses the same helper.
- **The list gets `[clients.<c>.hosting]`**: project, environment, server, GitHub App source, the two networks and their destinations, and the Change Manager and Postgres images, each pinned by its digest.
- **Coolify creates** (`coolify.py`): `POST /api/v1/applications/private-github-app` (201), `/api/v1/databases/postgresql` (200), `/api/v1/applications/dockerimage` (201). Each reply must give a uuid of Coolify's shape, or the create gets `VendorFailed`.
- **Instance-side callers**: the contracts are in `landlord_create_reply.py` and `landlord_create_{app,database,change_manager}.py`; `CreateCaller` is in `landlord_create_caller.py`. Replies are checked whole. `send_ask` and `post_permit` moved into `landlord_replies.py`, and `LandlordCaller._send` now calls them. Nothing calls the creates yet.
- **The Bitwarden token (item 4)**: the place ask did not place it, because `bitwarden-token` was a reserved name and refused. I closed that gap in the place ask. `PLACED_ONCE` places it only where no file is there yet. Asked again with the same value, it answers placed without writing. Another value gets the one refusal. Checking and writing happen under one lock per container. The landlord credential and the Warden's stop are still never placed (`NEVER_PLACED`).

## Checks
- `pytest tests/landlord tests/identity_and_secrets/landlord`: 3174 passed, 1 failed. The failure is the recorded `image/test_rule_33` (no `images/landlord/` on main).
- `pyright`, `ruff check` and `ruff format`: 0 errors.
- `make check` (local, `SDS_TEST_DATABASE=…/sds_test_hq_w_604`, after merging `origin/main`): every check passed except tests. Of 18540 collected, the one failure is `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`. Its nested run fails on the known local-DB tests (`tests/instance/web/test_health.py`, `fe_sendauth: no password supplied`; earlier reports record the same). The only recorded failure is `image/test_rule_33`. CI is the authority.
- `/code-review` (high): 8 findings. I fixed 4: the kind is checked on a repeat (app vs Change Manager), the database image comes from the landlord's list, a record's kind is type-checked, and a docstring is reflowed. Kept as concerns: repeat parameters aren't compared (HQ's call), an unfinished record is held, one bad record fails every client's asks (as a bad list file already does), and the digest sent as a tag.
- `code-standards risk`: **high-risk** (the secrets rules). `vendor-review` seats: Claude and Codex. agy is off by configuration. 4 findings, 0 dropped. **Reproduced**: a client taken off the list could still reach its created apps, and Path.glob hid an unlistable `created/` folder. **Cited**, fixed with threaded tests: two clients could take one free name at once (now one global creates lock), and the Bitwarden token's check and write raced. Cited and not fixed: digest as tag (for R6).

## Concerns
- **R6 must confirm on the dev Coolify**: the three endpoints and their statuses (201/200/201); a digest given as `docker_registry_image_tag` (`sha256:…`) pulls `name@sha256:…`; `instant_deploy` (false for apps, true for databases and Change Manager); `build_pack: dockerfile`; that `limits_cpus` and `limits_memory` apply; and that no domain is set (Coolify's default, or a later step).
- **A create left unfinished** (Coolify failed or no answer) holds its name and its share. Every later ask for it answers 503. The Warden checks Coolify, removes any resource there, then deletes `state/created/<name>.json`; `create_asks.py`'s docstring states this. A failure known to mean nothing was sent could free the record automatically. I left that for later.
- **Hand-listed apps have no limits**, so they don't count against the share. Only launches and created resources do.
- The one refusal for a name another client holds tells the asker that the name is taken. A create can't avoid that without prefixing names.
- `landlord.py` and `landlord_place.py` aren't on the handoff's list of owned files. I made small edits to each (`_send` now calls `send_ask`; the place contract gains `PLACED_ONCE` and `NEVER_PLACED`). No other worker owns them.

## Calls
- The asker names the resource, and the landlord gives it that name: the simplest reading that fits both "replies with the name it gave it" and "same name returns the same".
- Created resources go in the landlord's journal (`state/created/`), not the TOML list, which only a person edits. The list and the journal merge at each ask.
- Hosting facts and both images are listed per client (`[clients.<c>.hosting]`), not in settings. This avoids `__main__.py` (W-600's), and it follows "refuses on its own knowledge".
- The database image is the landlord's (from its list), not the ask's, after the review. It matches Change Manager's.
- Over the share is a 403 `over_share` refusal (a new `Refusal`), not a 503, because the handoff says "refuses".
- An app and a Change Manager both go in `client.apps`, so deploy and place reach them. A hand-listed app answers a repeat of either kind.
- Port and branch are in the app ask; port is in the Change Manager ask. Build pack is fixed to `dockerfile`.

## Rules followed
- 5, 6, 9, 10, 27, 36: don't apply (no stage flow, release, or acceptance in this change).
- 11: each request's log line names the asking client and the resource.
- 12: creates act only on the asking client's list. A client taken off the list reaches nothing.
- 14: a client's differences are list entries, not code.
- 15: the asks are part of the one repeatable creation process. That tool isn't built (HQ's call).
- 18: refusals come from the landlord's own list (networks, repositories, names), tested in `creates/test_rule_18.py`.
- 19, 26: apps and databases go on the apps network, Change Manager on the instance network, each only on its own kind's network.
- 21: a repeat answers the same resource, even across a restart. Unfinished creates are never asked twice (`creates/test_rule_21.py`).
- 23: the credential appears only in the Authorization header and is scrubbed from reasons. The token value is never echoed or logged.
- 25: each create makes one named resource, and each Coolify call sends one path.
- 28: the journal is the landlord's own; the instance's record isn't touched.
- 30: Coolify's and the landlord's replies are checked whole (`creates/test_rule_30.py`, `create/test_rule_30.py`).
- 33: both images are pinned by digest in the list, and a tag makes the list unreadable (`creates/test_rule_33.py`).
- 35: the Warden's stop file is never placed (`NEVER_PLACED`).

## Standards followed
- Code Brain 5: no secret, header, or body is logged. Reasons never hold Coolify's text.
- Code Brain 4: each except either answers or logs, with a "Not swallowed" note.
- Code Brain 3: the server's existing JSON log line covers the new asks.
- Infra Brain 2, 591–593: no secret is committed. Tests use values made at run time. The `secrets` check passed.
- Infra Brain 3: no `:latest`. The images are digest-pinned, and tags are refused.
- Infra Brain 211: the PR targets `main`.
- Roads: ruff, pyright, and tests written before the code they guard.
