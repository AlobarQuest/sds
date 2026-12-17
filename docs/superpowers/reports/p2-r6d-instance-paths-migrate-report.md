Outcome: done

# R6d: the instance serves its paths, and an entry point applies the record's migrations

## What I built

- **Gap 2:** `sds-instance` (`src/sds/instance/run.py`) reads the commit from `/opt/sds/commit`. It refuses to start (exit 2) without one, on a bad setting (naming it), or when Change Manager's credential can't be read (naming `change_manager_credential`). `src/sds/instance/serving.py` builds the web application from the runner's wiring (`instance_application`). The server config is Change Manager's: JSON logs, no access log, no server header, port 8000. `together` runs uvicorn on a thread beside the runner. SIGTERM stops both and exits 0. If either stops alone, or the runner raises, the other stops too and the process exits 1. The instance's Dockerfile now has `EXPOSE 8000`.
- **Revision:** the instance's `/health/live` also gives the commit in `COMMIT_FIELD`. `live_routes(..., names_the_commit=False)` leaves Change Manager's reply unchanged.
- **Credential:** `instance_secrets.change_managers_credential` reads it by name through the secret store (new setting `change_manager_credential_secret`). It returns a `ChangeManagerCredential` listing the fingerprint alone. `wire(..., credential=)` keeps that one object on `Wired.credential`, and the web application gets the same object.
- **Gap 4:** `sds-migrate-record` (`src/sds/instance/migrate_record.py`, in `[project.scripts]`) reads the instance's settings file: host, port, database, `record_role`, and the new `record_owner_role`. It takes the owner's password on stdin, which goes only into the connection's parameters. It runs `migrate` and `let_read_and_add` and exits 0. Couldn't connect exits 3, a failed step 1, a refusal 2. `outside.record_engine` is now the one engine builder for both callers.
- **Runbook:** gaps 2 and 4 are closed and gap 3 narrowed. Changed steps: W3 (mint `devtest-change-manager-credential`), S11 (the command), S12 (domain, port, credential, check), S13 (P1 of the credential), and S15 (blocked by gap 5 only). Also the secrets and settings tables, the instance example settings, and an instance entry in `services.example.toml`.
- **End to end:** the instance is now served through `instance_application`.

## Checks

- `make check` (local throwaway PostgreSQL 18, `SDS_TEST_DATABASE`) on the final tree, after all review fixes: **all checks: passed. 18,721 tests collected, 18,721 passed.** Lint, format, types, words, areas, secrets, pins, image pins, and exception text all passed, with 0 recorded failures.
- `code-standards risk`: high-risk (`instance_secrets.py`). `/code-review` (high): 8 nits and no bugs. I fixed 5: shutdown moved into `finally`, a server exception is logged as JSON, the S12 check also looks for "the server couldn't start", couldn't connect is named as such, and there's one engine builder. The other 3 are under concerns.
- Vendor review: Claude and Codex ran; agy was off by configuration. It kept 2 findings, and I reproduced and fixed both:
  - The runner could start a pass before the server had bound its port. Now it waits until the server is listening; on a taken port it never runs.
  - Shutdown had no bound. It now has `timeout_graceful_shutdown=10`.

## Concerns

- **Existing test, not mine:** `tests/change_manager/test_sign_in_routes.py::test_a_callback_giving_an_error...` fails when `tests/end_to_end` runs before it. It fails the same way on `main` (4b51e93), because the end-to-end test leaves the root logger configured. The normal order passes.
- **Two stores, two logins:** `run._parts` builds a second Bitwarden store to read the credential, so the start logs in twice. Sharing one store means changing `outside_parts`, which `members_and_directives/onboard_by_hand.py` (not my area) also calls.
- **New required settings:** `record_owner_role` and `change_manager_credential_secret` are now required. Any existing settings file needs both. Only the dev run's file exists, and the example is updated.
- **The instance has a public domain** (S12), so Change Manager can reach it through the proxy. Its paths need the credential and a login token. Whether a member's app can reach that domain (rule 19) is a question for the network design, not for this code.
- **Files outside my listed areas:** I edited `tests/landlord/dev_kit/test_settings_examples.py` (one line: `wire` now takes the credential), `deploy/dev/*.example.toml`, and `docs/operations/dev-coolify-secrets-and-settings.md`. All three are tied to the runbook.

## My calls

- Change Manager's credential's store name is `change_manager_credential`, and its setting is `change_manager_credential_secret`: the existing pattern. B2 may rename them.
- The credential is a field on `Wired`, taken by `wire`, because the handoff says to expose it in the wiring. The record's engine is a field on `Outside`, because health needs the running engine.
- The migrate command reads the instance's own settings file, so the record's settings have one home. The owner role became an instance setting.
- Exit codes: 0 passed, 1 failed, 3 couldn't check (as in `make check` and `verify.py`), 2 refused.
- A server-error alert is `critical`, keyed by instance plus route and exception type (`alert_keys.ServerErrorAlerts`).
- The instance's port is 8000, as Change Manager's is.
- `live_routes` takes a flag, so I didn't touch Change Manager's code.

## Rules followed

- 1, 2, 7, 8, 31, 4, 5, 6, 10, 27, 36, 9, 17: no flow, decision, approval, or release behavior changed.
- 11: unchanged. The record still names who acted; the migrate command adds no entry.
- 21: `test_rule_21_a_second_run_of_the_migrations_command_does_no_harm`. A retry of the command is safe.
- 25: no module act changed.
- 30: the credential comes through the store's `read`, which checks the reply before it's used.
- 28: the command runs as the owner. The running role is granted only read and add (`let_read_and_add`).
- 29: the migrations are `sds.record`'s, unchanged. The command only applies them.
- 12: the credential is read from the client's own SDS project, by the instance's own token.
- 18: no hosting credential is added to the instance.
- 19: the instance reaches out, and the app has no path to call. The domain is a concern, above.
- 23: the owner's password goes from stdin to the connection only (`test_rule_23_*` in `tests/instance/migrate`). The credential is kept as a fingerprint. No value is logged.
- 24: n/a.
- 26: the web application gets only the credential's fingerprint. The owner role is used only by the one-shot command.
- 3: no self-change. The command ships in the image.
- 14: everything new is a setting or code every instance has.
- 15: the runbook gives exact commands for S11 to S13.
- 20: the start refuses on a bad or missing setting, naming it; the two new settings are covered by the parametrized rule 20 tests. It also refuses with no commit or no credential.
- 32: the new settings are a bounded name and a Bitwarden ID with no default, and a setting that can't be read refuses.
- 33: the Dockerfile's pins are unchanged, and uvicorn is pinned in the lock.
- 35: the Warden's stop still gates the runner. Serving reads it through the same wiring.

## Standards followed

- Code Brain 5: no secret is logged. Refusals name the secret and why, never a value.
- Code Brain 4: every `except` that doesn't re-raise logs and carries a "Not swallowed" reason.
- Code Brain 3: JSON logs on stdout, uvicorn's too (`server_log_config`).
- Infra Brain 2: no secrets committed. The examples hold made-up UUIDs.
- Infra Brain 3: no `:latest`. The image stays pinned by digest.
- Infra Brain 9: python 3.12-slim base, unchanged.
- Infra Brain 211: PR against `main`.
- Infra Brain 591, 592, 593: no BWS token anywhere. The secrets scan passed.
- Roads `linting-formatting`, `ci-gate`, `testing-strategy`: ruff, pyright, and `make check` pass, with a test for each behavior.
- Secrets (`build-agent-secrets.md`), and Code Brain road `secrets-handling`: secrets are read at runtime from the store by ID, or from stdin, and never from an argument or the environment.
