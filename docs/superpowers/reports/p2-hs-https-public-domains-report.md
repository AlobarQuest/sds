Outcome: done

# HS: every public domain served over HTTPS, plain HTTP redirected

## What I built
- **Landlord create (1).** The app and Change Manager create asks now carry `domains`: one or more bare hosts, each listed once. The landlord sends Coolify `domains` as `https://<host>,…`, with `is_force_https_enabled: true`, `autogenerate_domain: false` and `force_domain_override: false`, on both `private-github-app` and `dockerimage` (field names from Coolify's v4 `openapi.json`). The landlord refuses a domain that isn't one of the client's own names for that kind, with `not_on_the_list` (rule 18). An app may use the client's `apps` hosts and a Change Manager its `instance` hosts, as `SDS_LANDLORD_CLIENT_NAMES` lists them. The fake hosting records the domains it was sent.
- **Onboarding sends them.** The app's domains are its footprint's running-commit and health hosts, each once. The Change Manager's domain is the instance's `change_manager_host` setting (`onboard_member.py` → `creates_from`).
- **Readiness (2).** `Readers` gains `https`. The new reader `sds/modules/https_redirect/reader.py` sends one plain-HTTP `GET /` to port 80. It follows no redirect, sends no credential and reads no body. The check passes only on a 301, 302, 307 or 308 whose `Location` is `https://` on exactly the same host (`:443` allowed, no userinfo, no backslash). Any other reply fails, naming the host in the missing item. A read that can't be made is couldn't check. For an app that onboarding creates, the check is couldn't check: not yet there.
- **(3)** `https_sender.py` and the outbound guard only send `https://`; I confirmed this and changed nothing there. I removed the "not settled" note from `running_commit/reader.py`.

## Checks run
- Touched areas plus end-to-end and checks (`tests/{end_to_end,instance,members_and_directives,landlord,identity_and_secrets,modules,checks}`), against a throwaway PostgreSQL: **12038 passed**.
- Every `make check` step except the full test run: lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text and secret names all **passed**. The handoff leaves the full suite to CI.
- I ran the reader against a real local `http.server` with a real `http.client`: a 301 to https passed, a 200 failed, and a closed port gave couldn't check.
- `code-standards risk` said **high-risk**, because the change touches `identity_and_secrets` paths. So I ran both reviews:
  - `/code-review` gave 4 nits. I fixed one: the missing item now names the host. The rest are under Concerns.
  - Vendor review: Claude and Codex ran, and agy was off by configuration. Codex found one high finding, reproduced: a `Location` like `https://other\@app.example.test/` passed the same-host check. It is **fixed**, with regression cases in `test_rule_30.py`. Its medium finding, version skew, is under Concerns.

## Concerns
- **Version skew.** `domains` is a new required key on the `/v1/create-*` contracts. A landlord and an instance on different releases answer each other's creates with 400. This fails closed, since nothing is created, but the landlord and the instances should ship this release together before the next onboarding.
- **A Change Manager can take its own instance's host.** `ClientNames.instance` doesn't tell the instance's host from the Change Manager's, so a Change Manager could be given the client's instance host. This stays within one client. Fixing it needs the setting split, which is outside these files.
- **A repeat create doesn't change domains.** Asking again for a name the client already holds answers created and leaves its domains as they were. This matches how every other field behaves. No ask changes a domain after the create, and apps listed by hand keep whatever domains they have.
- **Plain HTTP bypasses the guard.** The redirect reader is the only plain-HTTP read, outside the outbound guard. Like the guard, it checks the host's shape, not the address the host resolves to.
- **`http://` can't reach readiness.** The footprint stores hosts only as bare DNS names and refuses `http://` before keeping one, so readiness never sees an `http://` host.
- **Outside "Yours".** To carry the domain I changed files beyond the handoff's list: `identity_and_secrets/landlord_create_{app,change_manager,reply}.py`, `members_and_directives/onboarding_file.py` and `instance/onboard_member.py`. None is on the "Don't touch" list.

## My calls
- **Bare hosts in the ask, normalised by the landlord.** The ask takes bare hosts and the landlord adds `https://`. An ask that sends `http://…` or `https://…` gets a 400. The ask can't express plain HTTP at all.
- **Domains come from the instance, checked by the landlord.** The landlord checks each one against its own `client_names` list, so no new setting and no change to `clients.py` (rule 18/30).
- **Every app and Change Manager create needs at least one domain.** Each one is public, and leaving it empty would let Coolify generate a domain.
- **Coolify's 409 (domain conflict) is still treated as "may have made it",** as the existing test has it. A conflict leaves the create couldn't check, which is safe.
- **The redirect check reads `/` once per distinct host.** The handoff asked for the redirect per host, not per path.

## Rules followed
- 5, 6, 9, 10, 27, 36: n/a. No stage flow, Verify or Release logic changed.
- 11, 28: n/a. Nothing written to the record.
- 14: HTTPS is code, not a setting, the same in every instance.
- 15, 33: n/a. No instance creation or pins changed.
- 18: domains are checked against the landlord's own client names; another client's domain is refused (`test_rule_18_a_domain_not_the_clients_own_for_the_kind_is_refused`).
- 19: the reader only reaches into the app.
- 21: a repeat create is safe. The redirect read is a GET with no side effects.
- 23: no credential is sent on the plain-HTTP read. Errors and reasons name the error's type, never the app's text.
- 25: each create sends only its own resource's domains.
- 26: the reader has no credential and no access beyond one GET.
- 30: the ask's domains are shape-checked before use. Coolify's reply is checked as before. The app's `Location` is checked exactly (`tests/modules/https_redirect/test_rule_30.py`).
- 35: no change; the Warden's stop isn't bypassed by any acting step (the reader is a read in a Warden-run command).

## Standards followed
- Code Brain 3: no new logging; the existing JSON stdout logs are untouched.
- Code Brain 4: each except either returns couldn't check or False, with an inline justification.
- Code Brain 5: no secret, header or body is logged; reasons never repeat the app's text.
- Infra Brain 2, 591-593: no secret, `.env` or token added.
- BWS standards: no secret is touched.
- Memory: I ran the touched areas locally; CI runs the full suite.
